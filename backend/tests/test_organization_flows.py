"""Organization approval and college summaries preserve audience boundaries."""
import os
os.environ.setdefault('MONGODB_URL','mongodb://127.0.0.1:27017/organization_flow_unit')
os.environ.setdefault('JWT_SECRET','synthetic-organization-flow-test-secret')

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app.recruitment.organization_flows import ApprovalRequest, college_interview_status, request_approval
from app.recruitment.schemas import OrganizationReview
from app.routes.recruitment import verify_organization
from app.recruitment.core import org_access
from app.recruitment.interviews import booking_action
from app.recruitment.schemas import Action


class OrganizationFlowTests(TestCase):
    def test_suspended_company_cannot_confirm_a_previously_sent_offer(self):
        booking={'_id':'interview','org_id':'org','status':'offered','version':1,
                 'candidate_email':'student@example.com','interviewer_id':'expert'}
        def record(_db, collection, _id, session=None):
            return booking if collection=='recruitment_bookings' else {'verification':'suspended'}
        with patch('app.recruitment.interviews.transact',side_effect=lambda _db, action: action(None)), patch('app.recruitment.interviews.get_record',side_effect=record), patch('app.recruitment.interviews.role_for_booking',return_value='interviewer'), patch('app.recruitment.interviews.gate_resources') as gates, patch('app.recruitment.interviews.approved_professional'), patch('app.recruitment.interviews.save_booking') as save:
            with self.assertRaises(HTTPException) as failure:
                booking_action('interview',Action(version=1,action='accept_offer',conflict_clear=True),object(),{'_id':'expert'})
        self.assertEqual(failure.exception.status_code,409)
        self.assertIn('organization:org',gates.call_args.args[1])
        save.assert_not_called()

    def test_interviewer_can_decline_their_offer_after_losing_approval(self):
        booking={'_id':'interview','org_id':'org','status':'offered','version':1,
                 'candidate_email':'student@example.com','interviewer_id':'expert'}
        with patch('app.recruitment.interviews.transact',side_effect=lambda _db, action: action(None)), patch('app.recruitment.interviews.get_record',return_value=booking), patch('app.recruitment.interviews.role_for_booking',return_value='interviewer'), patch('app.recruitment.interviews.gate_resources'), patch('app.recruitment.interviews.approved_professional') as eligibility, patch('app.recruitment.interviews.save_booking'), patch('app.recruitment.interviews.audit'), patch('app.recruitment.interviews.booking_view',return_value={}):
            booking_action('interview',Action(version=1,action='decline_offer',note='I am unavailable for this interview.'),object(),{'_id':'expert'})
        eligibility.assert_not_called()
        self.assertEqual(booking['status'],'declined')

    def test_college_status_does_not_leak_feedback_or_private_record_fields(self):
        booking = {'_id':'interview','status':'reviewed','org_name':'Company',
            'job_snapshot':{'title':'Engineer','instructions':'private instructions'},
            'released_evaluation':{'revision':1},'released_decision':'shortlist','decision':'hire',
            'evaluation':{'internal_notes':'private'},'meeting_url':'https://private.example.com',
            'candidate_email':'private@example.com','finance':{'paid_out_minor':9}}
        hidden = college_interview_status(booking)
        self.assertFalse(hidden['feedback_released'])
        self.assertEqual(hidden['decision'],'pending')
        for key in ['evaluation','released_evaluation','meeting_url','candidate_email','finance']:
            self.assertNotIn(key, hidden)
        self.assertEqual(hidden['job_snapshot'], {'title':'Engineer'})
        shared = college_interview_status({**booking,'release_to_college':True})
        self.assertTrue(shared['feedback_released'])
        self.assertEqual(shared['decision'],'shortlist')

    def test_owner_request_becomes_pending_without_granting_approval(self):
        db = SimpleNamespace(recruitment_organizations=MagicMock())
        db.recruitment_organizations.update_one.return_value.modified_count = 1
        user = {'_id':'owner'}
        with patch('app.recruitment.organization_flows.org_access', return_value=({'version':2,'verification':'unverified'},'owner')) as access, patch('app.recruitment.organization_flows.transact', side_effect=lambda _db, action: action(None)), patch('app.recruitment.organization_flows.audit'):
            request_approval('org', ApprovalRequest(version=2,message='Synthetic business identity evidence for manual review.'),db,user)
        self.assertTrue(access.call_args.kwargs['owner'])
        changes = db.recruitment_organizations.update_one.call_args.args[1]
        self.assertEqual(changes['$set']['verification'],'pending')
        self.assertEqual(changes['$set']['approval_request']['requested_by'],'owner')
        self.assertEqual(changes['$inc']['version'],1)

    def test_stale_or_already_approved_request_cannot_write(self):
        for org in [{'version':3,'verification':'unverified'},{'version':2,'verification':'approved'}]:
            db = SimpleNamespace(recruitment_organizations=MagicMock())
            with patch('app.recruitment.organization_flows.org_access', return_value=(org,'owner')), patch('app.recruitment.organization_flows.transact', side_effect=lambda _db, action: action(None)):
                with self.assertRaises(HTTPException) as failure:
                    request_approval('org', ApprovalRequest(version=2,message='Synthetic organization evidence for testing.'),db,{'_id':'owner'})
            self.assertEqual(failure.exception.status_code,409)
            db.recruitment_organizations.update_one.assert_not_called()

    def test_admin_cannot_approve_own_organization(self):
        db=SimpleNamespace(recruitment_memberships=MagicMock(),recruitment_organizations=MagicMock())
        db.recruitment_memberships.find_one.return_value={'user_id':'operator','active':True}
        with patch('app.routes.recruitment.transact', side_effect=lambda _db, action: action(None)), patch('app.routes.recruitment.gate_resources'), patch('app.routes.recruitment.get_record',return_value={'version':1}):
            with self.assertRaises(HTTPException) as failure:
                verify_organization('org',OrganizationReview(version=1,status='approved',note='Synthetic administrator review.'),db,{'_id':'operator','recruitment_admin':True})
        self.assertEqual(failure.exception.status_code,403)
        db.recruitment_organizations.update_one.assert_not_called()

    def test_platform_approval_is_required_even_for_admin_started_business_work(self):
        db=SimpleNamespace(recruitment_memberships=MagicMock())
        with patch('app.recruitment.core.get_record',return_value={'kind':'company','verification':'pending'}):
            with self.assertRaises(HTTPException) as failure:
                org_access(db,'org',{'_id':'admin','recruitment_admin':True},approved=True)
        self.assertEqual(failure.exception.status_code,409)
