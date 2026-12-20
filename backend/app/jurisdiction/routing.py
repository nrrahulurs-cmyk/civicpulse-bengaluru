"""Bengaluru routing recommendations and the roster gate for internal assignment."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Jurisdiction, Officer, Organization, StaffScope, Ward
from app.db.models.actors import Permission, RolePermission

TRIAGE = "unassigned_triage"
CORPORATIONS = frozenset(("CENTRAL", "EAST", "NORTH", "SOUTH", "WEST"))

_DEPARTMENTS = {
    "roads": "Roads and footpaths",
    "waste_management": "Solid waste management",
    "sanitation_drainage": "Sanitation and drainage",
    "water": "Water supply",
    "electricity": "Electricity distribution",
    "street_lights": "Street lighting",
    "public_health": "Public health and parks",
    "public_safety": "Public infrastructure and safety",
}


@dataclass(frozen=True)
class Route:
    organization: Organization
    ward: Ward | None
    jurisdiction_id: int | None
    department: str
    officer: Officer | None
    suggested_code: str | None
    reason: str

    @property
    def unassigned(self) -> bool:
        return self.officer is None


def department_for(category: str) -> str:
    return _DEPARTMENTS.get(category, "General civic triage")


def recommend_org(category: str, description: str, ward: Ward | None, db: Session) -> str | None:
    if ward is None:
        return None
    municipality = db.get(Organization, ward.org_id)
    if municipality is None or municipality.code not in CORPORATIONS:
        return None
    if category == "water":
        return "BWSSB"
    if category == "electricity":
        return "BESCOM"
    if category == "waste_management":
        return "BSWML"
    if category == "sanitation_drainage":
        report = description.casefold()
        stormwater = any(word in report for word in ("stormwater", "storm water", "ರಾಜಕಾಲುವೆ", "ಮಳೆನೀರು"))
        sewer = any(word in report for word in ("sewage", "sewer", "underground drainage", "ಒಳಚರಂಡಿ", "ಕೊಳಚೆ"))
        if stormwater and sewer:
            return None
        if sewer:
            return "BWSSB"
        if stormwater or any(word in report for word in ("public toilet", "ಸಾರ್ವಜನಿಕ ಶೌಚಾಲಯ")):
            return municipality.code
        return None  # A drain might belong to either operator.
    if category == "public_safety" and any(
        phrase in description.casefold() for phrase in ("traffic signal", "traffic light", "ಸಂಚಾರ ಸಿಗ್ನಲ್")
    ):
        return "BTP"
    if category in _DEPARTMENTS:
        return municipality.code
    return None


def authorized_officers(db: Session, org: Organization, ward: Ward, jurisdiction_id: int | None) -> list[Officer]:
    """Require explicit active scopes, an approved identity and triage authority."""
    stmt = (
        select(Officer).join(StaffScope, StaffScope.officer_id == Officer.officer_id)
        .join(RolePermission, RolePermission.role_code == StaffScope.role_code)
        .join(Permission, Permission.permission_id == RolePermission.permission_id)
        .where(
            Officer.is_active.is_(True), Officer.is_demo.is_(False), Officer.approved_at.is_not(None),
            Officer.role_code == StaffScope.role_code, StaffScope.is_active.is_(True),
            StaffScope.granted_by_officer_id.is_not(None), StaffScope.org_id == org.org_id,
            Permission.code == "grievance:triage",
            or_(RolePermission.scope == "org", RolePermission.scope == "ward"),
            or_(StaffScope.jurisdiction_id.is_(None), StaffScope.jurisdiction_id == jurisdiction_id),
            or_(
                (RolePermission.scope == "org") & StaffScope.ward_id.is_(None),
                StaffScope.ward_id == ward.ward_id,
            ),
        )
        .order_by(Officer.officer_id)
        .distinct()
        .limit(100)
    )
    return list(db.scalars(stmt))


def choose_route(
    db: Session, *, ward: Ward | None, category: str, description: str,
    requested_code: str | None = None, requested_officer: int | None = None,
    category_requires_review: bool = False,
) -> Route:
    suggested = requested_code or recommend_org(category, description, ward, db)
    department = department_for(category)
    reason = "location_requires_review" if ward is None else "responsibility_requires_review"
    if ward is not None and category_requires_review:
        reason = "category_requires_review"
    elif ward is not None and suggested and suggested != "GBA":
        target = db.scalar(select(Organization).where(
            Organization.code == suggested, Organization.is_active.is_(True),
        ))
        if target is not None and (
            (target.org_type == "corporation" and target.org_id == ward.org_id)
            or target.org_type == "parastatal_agency"
            or (target.org_type == "department" and target.parent_org_id == ward.org_id)
        ):
            jurisdiction_id = ward.jurisdiction_id if target.org_id == ward.org_id else db.scalar(
                select(Jurisdiction.jurisdiction_id).where(Jurisdiction.org_id == target.org_id)
                .order_by(Jurisdiction.jurisdiction_id).limit(1)
            )
            staff = authorized_officers(db, target, ward, jurisdiction_id)
            officer = next((item for item in staff if item.officer_id == requested_officer), None)
            if requested_officer is None and len(staff) == 1:
                officer = staff[0]
            if officer is not None:
                return Route(target, ward, jurisdiction_id, department, officer, suggested, "authorized_staff")
            reason = "multiple_staff_options" if staff else "no_authorized_staff"
        else:
            reason = "organization_unavailable"
    admin = db.scalars(select(Organization).where(Organization.code == "GBA")).one()
    admin_jurisdiction = db.scalar(select(Jurisdiction.jurisdiction_id).where(Jurisdiction.org_id == admin.org_id))
    return Route(admin, ward, admin_jurisdiction, department, None, suggested, reason)
