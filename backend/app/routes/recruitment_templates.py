"""Company-scoped, editable starting points for future openings."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, model_validator
from pymongo.errors import DuplicateKeyError

from app.recruitment.core import audit, get_record, identifier, now, org_access, transact, user_id
from app.recruitment.schemas import Input, Opening
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db

router = APIRouter(prefix="/recruitment", tags=["recruitment templates"])


class Template(Input):
    name: str = Field(min_length=2, max_length=120)
    opening: Opening

    @model_validator(mode="after")
    def reusable_only(self):
        if self.opening.partner_college_ids:
            raise ValueError("Choose partner colleges on each opening; they are not saved in templates")
        return self


@router.get("/organizations/{org_id}/templates")
def templates(org_id: str, offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
              db=Depends(recruitment_db), user=Depends(require_user)):
    org_access(db, org_id, user, kind="company")
    query = {"org_id": org_id}
    items = list(db.recruitment_templates.find(query).sort([("created_at", -1), ("_id", -1)]).skip(offset).limit(limit))
    total = db.recruitment_templates.count_documents(query)
    return {"items": items, "offset": offset, "limit": limit, "total": total, "has_more": offset + len(items) < total}


@router.post("/organizations/{org_id}/templates", status_code=201)
def create_template(org_id: str, body: Template, db=Depends(recruitment_db), user=Depends(require_user)):
    def create(session):
        org_access(db, org_id, user, write=True, kind="company", session=session)
        row = {"_id": identifier(), "org_id": org_id, "name": body.name,
               "name_key": body.name.casefold(), "opening": body.opening.model_dump(),
               "created_by": user_id(user), "created_at": now()}
        try:
            db.recruitment_templates.insert_one(row, session=session)
        except DuplicateKeyError as exc:
            raise HTTPException(409, "A template with this name already exists. Choose another name.") from exc
        audit(db, user, "template_created", row["_id"], org_id, session=session)
        return row
    return transact(db, create)


@router.delete("/organizations/{org_id}/templates/{template_id}")
def delete_template(org_id: str, template_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    def remove(session):
        org_access(db, org_id, user, write=True, kind="company", session=session)
        row = get_record(db, "recruitment_templates", template_id, session)
        if row["org_id"] != org_id:
            raise HTTPException(404, "Template not found")
        db.recruitment_templates.delete_one({"_id": template_id, "org_id": org_id}, session=session)
        audit(db, user, "template_deleted", template_id, org_id, session=session)
        return {"message": "Template removed. Existing openings and interviews are unchanged."}
    return transact(db, remove)
