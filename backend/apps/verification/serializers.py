from rest_framework import serializers
from .models import (
    IdentityVerificationDocument,
    VerificationRequest,
    VerificationAction,
    DocumentType,
    SubjectType,
)


class DocumentUploadSerializer(serializers.Serializer):
    document_type = serializers.ChoiceField(choices=DocumentType.choices, error_messages={"invalid_choice": "Choose a supported document type."})
    owner_type = serializers.ChoiceField(choices=SubjectType.choices, error_messages={"invalid_choice": "Choose a valid profile type."})
    owner_id = serializers.UUIDField(error_messages={"invalid": "Select your profile again."})
    expires_at = serializers.DateField(required=False, allow_null=True, error_messages={"invalid": "Enter a valid expiry date."})


class ApplicantDocumentReceiptSerializer(serializers.ModelSerializer):
    class Meta:
        model = IdentityVerificationDocument
        fields = ("document_type", "file_name", "created_at", "expires_at")
        read_only_fields = fields


class ApplicantVerificationReceiptSerializer(serializers.ModelSerializer):
    class Meta:
        model = VerificationRequest
        fields = ("status", "applicant_notes", "reviewer_notes", "submitted_at", "reviewed_at")
        read_only_fields = fields


class IdentityVerificationDocumentSerializer(serializers.ModelSerializer):
    # Safe serializer: never includes s3_bucket or s3_key.

    class Meta:
        model = IdentityVerificationDocument
        fields = [
            "id",
            "owner_type",
            "owner_id",
            "document_type",
            "file_name",
            "file_size",
            "mime_type",
            "is_encrypted",
            "created_at",
            "expires_at",
            "verified_until",
            "is_active",
            "staff_notes",
        ]
        read_only_fields = fields


class VerificationRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = VerificationRequest
        fields = [
            "id",
            "subject_type",
            "subject_id",
            "status",
            "priority",
            "priority_reason",
            "assigned_to",
            "applicant_notes",
            "reviewer_notes",
            "submitted_at",
            "reviewed_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "priority",
            "priority_reason",
            "assigned_to",
            "reviewer_notes",
            "submitted_at",
            "reviewed_at",
        ]


class VerificationRequestDetailSerializer(serializers.ModelSerializer):
    documents = serializers.SerializerMethodField()

    class Meta:
        model = VerificationRequest
        fields = [
            "id",
            "subject_type",
            "subject_id",
            "status",
            "priority",
            "priority_reason",
            "assigned_to",
            "applicant_notes",
            "reviewer_notes",
            "internal_notes",
            "submitted_at",
            "reviewed_at",
            "documents",
        ]
        read_only_fields = fields

    def get_documents(self, obj):
        docs = IdentityVerificationDocument.objects.filter(
            owner_type=obj.subject_type,
            owner_id=obj.subject_id,
            is_active=True,
        )
        return IdentityVerificationDocumentSerializer(docs, many=True).data


class StaffApproveSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    reviewer_notes = serializers.CharField(required=False, allow_blank=True, default="")
    internal_notes = serializers.CharField(required=False, allow_blank=True, default="")


class StaffRejectSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=10)
    reviewer_notes = serializers.CharField(required=False, allow_blank=True, default="")
    internal_notes = serializers.CharField(required=False, allow_blank=True, default="")


class StaffMoreInfoSerializer(serializers.Serializer):
    reviewer_notes = serializers.CharField(min_length=10)
    internal_notes = serializers.CharField(required=False, allow_blank=True, default="")


class StaffSuspendSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=10)
    internal_notes = serializers.CharField(required=False, allow_blank=True, default="")


class StaffReinstateSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    internal_notes = serializers.CharField(required=False, allow_blank=True, default="")


class SubmitVerificationSerializer(serializers.Serializer):
    subject_type = serializers.ChoiceField(choices=SubjectType.choices, error_messages={"invalid_choice": "Choose a valid profile type."})
    subject_id = serializers.UUIDField(required=False, error_messages={"invalid": "Select your profile again."})
    english_offer_id = serializers.UUIDField(required=False, write_only=True)
    applicant_notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if "english_offer_id" in attrs:
            if attrs["subject_type"] != SubjectType.INSTRUCTOR or set(self.initial_data) != {
                "subject_type", "english_offer_id"
            }:
                raise serializers.ValidationError("Select only your submitted English offer.")
        elif "subject_id" not in attrs:
            raise serializers.ValidationError({"subject_id": "Select your profile again."})
        return attrs


class VerificationActionSerializer(serializers.ModelSerializer):
    actor_email = serializers.SerializerMethodField()

    class Meta:
        model = VerificationAction
        fields = [
            "id",
            "actor",
            "actor_email",
            "target_type",
            "target_id",
            "action",
            "previous_status",
            "new_status",
            "reason",
            "notes",
            "ip_address",
            "device",
            "browser",
            "country",
            "city",
            "performed_at",
        ]
        read_only_fields = fields

    def get_actor_email(self, obj):
        if obj.actor:
            return obj.actor.email
        return None
