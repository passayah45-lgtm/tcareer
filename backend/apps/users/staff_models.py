from uuid import uuid4
from django.conf import settings
from django.db import models
from django.db.models import Q, F
from common.models import BaseModel


class StaffDepartment(models.Model):
    code = models.SlugField(primary_key=True)
    name = models.CharField(max_length=100, unique=True)
    archived = models.BooleanField(default=False)


class StaffAppointment(BaseModel):
    department = models.ForeignKey(StaffDepartment,on_delete=models.PROTECT)
    holder = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="staff_appointments")
    issuer = models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.PROTECT,related_name="+")
    role = models.CharField(max_length=40)
    # Empty pathway denotes the whole English catalogue, not other languages or tenants.
    pathway = models.CharField(max_length=32,blank=True,default="")
    state = models.CharField(max_length=12,default="invited")
    source = models.CharField(max_length=12,default="appointment")
    delegate_roles = models.JSONField(default=list)
    version = models.UUIDField(default=uuid4,editable=False)
    invite_digest = models.CharField(max_length=64,blank=True,default="",editable=False)
    invite_until = models.DateTimeField(null=True)
    accepted_at = models.DateTimeField(null=True)
    starts_at = models.DateTimeField(null=True)
    ends_at = models.DateTimeField(null=True)
    reports_to = models.ForeignKey("self", null=True, on_delete=models.PROTECT, related_name="reports")
    responsibility = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["department","role","pathway","holder"],condition=~Q(state__in=["expired","revoked"]),name="staff_one_open_appointment"),
            models.CheckConstraint(condition=~Q(holder=F("issuer")),name="staff_no_self_appointment"),
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")) | Q(starts_at=None) | Q(ends_at=None),
                                   name="staff_positive_term"),
            models.CheckConstraint(condition=Q(state__in=["invited","active","suspended","revoked","expired"]),name="staff_known_state"),
        ]
        indexes=[models.Index(fields=["department","state","role"]),models.Index(fields=["holder","state"])]


class StaffRequest(BaseModel):
    """An authorization decision about a specific appointment, never a title or account role."""
    appointment = models.ForeignKey(StaffAppointment, on_delete=models.PROTECT, related_name="requests")
    version = models.UUIDField()
    predecessor = models.ForeignKey(StaffAppointment, null=True, on_delete=models.PROTECT, related_name="replacements")
    predecessor_version = models.UUIDField(null=True)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approver = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=20)
    state = models.CharField(max_length=16, default="pending")
    reason = models.CharField(max_length=240)
    decision = models.CharField(max_length=240, blank=True)
    decided_at = models.DateTimeField(null=True)
    deadline = models.DateTimeField(null=True)
    starts_at = models.DateTimeField(null=True)
    ends_at = models.DateTimeField(null=True)
    roles = models.JSONField(default=list)
    review_due = models.DateTimeField(null=True)

    class Meta:
        default_permissions = ()
        constraints = [
            models.CheckConstraint(condition=~Q(requester=F("approver")), name="staff_distinct_approver"),
            models.UniqueConstraint(fields=["appointment","kind"], condition=Q(state="pending"),
                                    name="staff_one_pending_request"),
        ]
        indexes = [models.Index(fields=["state","deadline"])]


class StaffIdentityDecision(BaseModel):
    holder = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="staff_identity_decisions")
    verifier = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="+")
    status = models.CharField(max_length=12)
    method = models.CharField(max_length=24)
    remarks = models.CharField(max_length=300,blank=True)
    local_qa = models.BooleanField(default=False)

    class Meta:
        constraints=[
            models.CheckConstraint(condition=~Q(holder=F("verifier")),name="staff_no_self_attestation"),
            models.CheckConstraint(condition=Q(status__in=["verified","rejected","revoked"]),name="staff_identity_status"),
        ]
        indexes=[models.Index(fields=["holder","local_qa","-created_at"])]
