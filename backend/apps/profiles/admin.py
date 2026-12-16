from django import forms
from django.contrib import admin, messages
from django.contrib.staticfiles import finders
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .activity_content import Definition
from .education_models import EnglishResource


class ResourceForm(forms.ModelForm):
    class Meta:
        model = EnglishResource
        fields = ("title","course","level","category","objective","definition","audio_file")

    def clean(self):
        values = super().clean()
        if values.get("course"):
            if values.get("definition") or values.get("audio_file"):
                self.add_error("definition","Course materials belong in the LMS.")
        else:
            try:
                schema=Definition(data=values.get("definition"))
                schema.is_valid(raise_exception=True)
                values["definition"]=schema.validated_data
            except ValidationError:
                self.add_error("definition","Use a valid English activity with complete instructions and answer choices.")
            audio=values.get("audio_file")
            if values.get("category")=="listening" and not audio:
                self.add_error("audio_file","Listening practice requires an available, rights-cleared audio asset.")
            if audio and not finders.find("english-practice/"+audio+".mp3"):
                self.add_error("audio_file","The reviewed audio asset is not available.")
        return values


@admin.register(EnglishResource)
class ResourceAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        from .english_study import language_resources
        return super().get_queryset(request).filter(pk__in=language_resources())

    form=ResourceForm
    list_display=("title","category","level","author","reviewer","approved_at","withdrawn")
    list_filter=("category","withdrawn")
    actions=("approve","withdraw")
    def has_delete_permission(self,request,obj=None):
        return False

    def has_change_permission(self,request,obj=None):
        return super().has_change_permission(request,obj) and (not obj or (obj.author_id==request.user.pk and not obj.approved_at))

    def save_model(self,request,obj,form,change):
        if not change: obj.author=request.user
        # A draft edited concurrently with approval may not overwrite the reviewed version.
        elif not EnglishResource.objects.select_for_update().filter(pk=obj.pk,author=request.user,approved_at=None).exists():
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied
        super().save_model(request,obj,form,change)

    def has_approve_permission(self,request):
        from common.permission_service import PermissionService
        return "" in PermissionService.editorial_scopes(request.user,legacy_only=True)["review"]

    @admin.action(permissions=["approve"],description="Approve reviewed English content and level mapping")
    @transaction.atomic
    def approve(self,request,queryset):
        count=0
        for r in queryset.select_for_update().filter(approved_at=None,withdrawn=False,local_qa=False).exclude(author=request.user):
            if r.course_id and r.course.instructor_id==request.user.pk: continue
            r.reviewer=request.user
            r.approved_at=timezone.now()
            r.save(update_fields=["reviewer","approved_at"])
            self.log_change(request,r,"Approved English content, rights and level mapping.")
            count+=1
        self.message_user(request,f"{count} independently reviewed resources approved.",messages.INFO)

    @admin.action(permissions=["approve"],description="Withdraw from English discovery and practice")
    @transaction.atomic
    def withdraw(self,request,queryset):
        for r in queryset.select_for_update().filter(withdrawn=False):
            r.withdrawn=True
            r.save(update_fields=["withdrawn"])
            self.log_change(request,r,"Withdrew English resource.")
