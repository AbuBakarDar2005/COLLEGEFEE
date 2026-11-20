from django.contrib import admin
from fees.models import (
    FeeHead, FeeStructure, Concession, Challan, ChallanItem,
    InstallmentPlan, Installment, Payment, FineRule, FineWaiver,
    BankStatementImport, BankStatementLine, CollegeBankConfig
)


@admin.register(FeeHead)
class FeeHeadAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'is_recurring', 'is_active')
    search_fields = ('name', 'code')


@admin.register(FeeStructure)
class FeeStructureAdmin(admin.ModelAdmin):
    list_display = ('program', 'semester', 'fee_head', 'amount')
    list_filter = ('program', 'semester', 'fee_head')


class ChallanItemInline(admin.TabularInline):
    model = ChallanItem
    extra = 0
    readonly_fields = ('fee_head', 'amount')


@admin.register(Challan)
class ChallanAdmin(admin.ModelAdmin):
    list_display = ('challan_no', 'student', 'term', 'due_date', 'total_payable', 'paid_amount', 'status')
    list_filter = ('term', 'status', 'due_date')
    search_fields = ('challan_no', 'student__roll_no', 'student__name')
    inlines = [ChallanItemInline]
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('receipt_no', 'challan', 'amount', 'payment_date', 'payment_method', 'received_by', 'is_reversed')
    list_filter = ('payment_method', 'is_reversed', 'payment_date')
    search_fields = ('receipt_no', 'challan__challan_no', 'reference_no')
    readonly_fields = ('created_at',)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Concession)
class ConcessionAdmin(admin.ModelAdmin):
    list_display = ('student', 'concession_type', 'discount_type', 'discount_value', 'valid_term', 'status', 'approved_by')
    list_filter = ('status', 'concession_type', 'valid_term')
    search_fields = ('student__roll_no', 'student__name')


@admin.register(FineRule)
class FineRuleAdmin(admin.ModelAdmin):
    list_display = ('rule_type', 'amount', 'grace_period_days', 'is_active')


@admin.register(FineWaiver)
class FineWaiverAdmin(admin.ModelAdmin):
    list_display = ('challan', 'amount', 'approved_by', 'created_at')


@admin.register(CollegeBankConfig)
class CollegeBankConfigAdmin(admin.ModelAdmin):
    list_display = ('bank_name', 'branch_name', 'account_number', 'iban', 'is_active')


admin.site.register(InstallmentPlan)
admin.site.register(Installment)
admin.site.register(BankStatementImport)
admin.site.register(BankStatementLine)
