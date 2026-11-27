from django.contrib import admin
from core.models import Program, Term, Student, AuditLog


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'duration_years', 'total_semesters', 'is_active')
    search_fields = ('name', 'code')
    list_filter = ('is_active',)


@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ('name', 'start_date', 'end_date', 'is_current')
    list_filter = ('is_current',)
    search_fields = ('name',)


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('roll_no', 'name', 'father_name', 'cnic', 'program', 'semester', 'section', 'is_active')
    list_filter = ('program', 'semester', 'section', 'is_active')
    search_fields = ('roll_no', 'name', 'father_name', 'cnic', 'phone')
    raw_id_fields = ('user',)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'user', 'action', 'model_name', 'object_id', 'ip_address')
    list_filter = ('action', 'model_name', 'timestamp')
    search_fields = ('detail', 'object_id', 'ip_address')
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False
