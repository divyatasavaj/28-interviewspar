"""Curated role scenarios applied to the existing spoken interview structure."""

from app.interview_flow import EXPERIENCE_DIFFICULTY, set_question_depth

# Topics identify the skill practiced; they do not supply a correctness rubric.
ROLE_QUESTIONS = {
    "frontend": [
        ("react", "A React search page sometimes shows results for an older query. How would you prevent stale responses from replacing the current results?"),
        ("accessibility", "A checkout dialog works with a mouse but traps keyboard users. How would you investigate and correct the focus behavior?"),
        ("javascript", "A page freezes while filtering a large list on every keystroke. What would you measure and change first?"),
        ("unit-testing", "A frontend form saves optimistically, but the API can reject the change. Which states and tests would you design?"),
        ("react", "Two components need the same editable draft. How would you decide where that state belongs and prevent one component overwriting another's changes?"),
    ],
    "backend": [
        ("rest-apis", "A payment provider retries the same webhook after a timeout. How would your API prevent a duplicate payment update?"),
        ("sql", "Two requests try to reserve the last available seat. How would you make the database update safe under concurrency?"),
        ("system-design", "An API's latency rises after a downstream service slows down. How would you investigate and limit the impact?"),
        ("application-security", "A user changes a record ID in an API URL and can access another customer's data. Where would you enforce ownership?"),
        ("unit-testing", "You are adding retry logic to an order service. What would you test before deploying it?"),
    ],
    "full-stack": [
        ("rest-apis", "Design the browser-to-database flow for submitting an order. Where would you validate inputs and handle a retry?"),
        ("react", "The frontend reports that a save failed, but the backend actually committed it. How would you make the UI and API reconcile this state?"),
        ("sql", "A dashboard query becomes slow as the customer table grows. How would you trace the request and choose an improvement?"),
        ("application-security", "A full-stack app supports multiple organizations. How would you keep each organization's data isolated across API calls and caches?"),
        ("unit-testing", "A release changes a form, API response, and database column together. Which tests and deployment order would you choose?"),
    ],
    "data-analyst": [
        ("sql", "A weekly sales report counts some orders twice after joining line items. How would you diagnose and correct the aggregation?"),
        (None, "A dashboard's conversion rate drops after a tracking change. How would you distinguish a product change from a data-quality problem?"),
        ("sql", "You need to compare new-customer retention across monthly cohorts. How would you define the cohort, denominator, and observation window?"),
        (None, "A business stakeholder asks whether a campaign caused revenue to rise. What evidence would you need before making that claim?"),
        ("python", "A CSV has missing amounts, duplicate transaction IDs, and valid zeros. What checks would you perform before presenting totals?"),
    ],
    "data-scientist": [
        ("machine-learning", "You are predicting customer churn with very few positive examples. How would you select metrics and a validation strategy?"),
        ("machine-learning", "A feature uses information recorded after the predicted event. How would you detect and prevent this leakage?"),
        ("python", "A dataset contains missing values and rare categories. How would you design preprocessing without leaking validation information?"),
        ("machine-learning", "A model performs well overall but poorly for a smaller customer group. How would you investigate the difference and report uncertainty?"),
        ("sql", "Before modeling, how would you verify that a join has preserved the intended observation unit and target labels?"),
    ],
    "ml-engineer": [
        ("machine-learning", "A model's offline accuracy stays stable while production errors increase. How would you inspect serving data and monitor drift?"),
        ("system-design", "A prediction API has a strict latency budget and an expensive model. How would you measure bottlenecks and evaluate batching or caching?"),
        ("ci-cd", "You need to release a new model alongside a preprocessing change. How would you version, validate, and roll back the pair?"),
        ("machine-learning", "Training and serving transform a categorical feature differently. How would you detect and prevent this mismatch?"),
        ("unit-testing", "What automated checks would you put around a model pipeline before allowing a newly trained artifact into production?"),
    ],
    "qa": [
        ("unit-testing", "A checkout retry occasionally creates two orders. How would you design a reproducible test and useful failure evidence?"),
        ("unit-testing", "An end-to-end test passes locally and fails intermittently in CI. How would you investigate without masking the failure?"),
        ("rest-apis", "You are testing a paginated API that requires authentication. Which boundary, permission, and consistency cases would you cover?"),
        ("unit-testing", "A team has many slow browser tests and little unit coverage. How would you choose which tests to move or add first?"),
        ("accessibility", "How would you test that a form's error messages are usable on mobile, with a keyboard, and with a screen reader?"),
    ],
    "devops": [
        ("ci-cd", "A deployment increases error rates while old and new application versions run together. How would you decide whether to pause or roll back?"),
        ("system-design", "A service restarts repeatedly under a traffic spike. Which metrics and logs would you inspect before changing resource limits?"),
        ("ci-cd", "A database migration must work with both the current and next application release. How would you sequence and verify the rollout?"),
        ("application-security", "A build job needs a production credential. How would you provide it and reduce exposure in logs and artifacts?"),
        ("ci-cd", "Your backup job reports success every night. How would you verify that the team can actually recover the service?"),
    ],
    "security": [
        ("application-security", "An API checks that users are signed in but lets them access any account ID. How would you demonstrate and fix the authorization gap?"),
        ("application-security", "An upload endpoint accepts a file with a misleading extension. Which validation and processing boundaries would you examine?"),
        ("application-security", "A password-reset link can be reused after a password change. How would you design and test single-use recovery links?"),
        ("system-design", "A shared cache returns one tenant's data to another tenant. How would you contain the incident and prevent recurrence?"),
        ("application-security", "A repository accidentally contains an active API credential. What immediate actions and follow-up checks would you take?"),
    ],
    "mobile": [
        (None, "A mobile user edits a form and the operating system stops the app in the background. How would you preserve and restore the draft?"),
        ("rest-apis", "A mobile upload is interrupted as the connection changes from Wi-Fi to cellular. How would you make retry behavior clear and safe?"),
        ("accessibility", "A mobile screen looks correct on one device but clips text at a larger system font size. How would you diagnose and test the layout?"),
        ("system-design", "An app must show useful data while offline. How would you choose what to cache and resolve edits when connectivity returns?"),
        ("unit-testing", "A mobile app handles deep links, permission denial, and backgrounding. Which lifecycle scenarios would you automate or test on devices?"),
    ],
    "product": [
        (None, "Users abandon an onboarding flow after the second step. How would you investigate the cause and choose a measurable improvement?"),
        (None, "Two customer groups request conflicting features and the team has one sprint available. How would you prioritize and explain the decision?"),
        (None, "A feature increases engagement but also increases support complaints. How would you evaluate whether to continue the rollout?"),
        (None, "You are planning an experiment for a new checkout flow. How would you choose success metrics, guardrails, and a stopping rule?"),
        (None, "A stakeholder asks for a dashboard without describing the decision it should support. How would you clarify the problem before defining requirements?"),
    ],
}


def apply_role_questions(questions, role_id, experience_level, variant=0, recent=None):
    """Replace only spoken expertise slots, retaining question IDs and other rounds."""
    pack = ROLE_QUESTIONS[role_id]
    offset = variant % len(pack)
    rotated = pack[offset:] + pack[:offset]
    recent = recent or set()
    candidates = sorted(rotated, key=lambda item: item[1] in recent)
    expertise = [question for question in questions
                 if question["round"] in {"technical", "calibration"} and not question.get("hands_on")]
    for question, (topic, prompt) in zip(expertise, candidates):
        question.update(prompt=prompt, base_prompt=prompt, skill_topic=topic,
                        source="role-catalog", role_id=role_id)
        set_question_depth(question, EXPERIENCE_DIFFICULTY[experience_level])
    return questions
