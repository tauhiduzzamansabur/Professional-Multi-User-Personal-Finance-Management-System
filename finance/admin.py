from django.contrib import admin

from .models import Account, AuditEvent, Category, LedgerEntry, LedgerReversal, Transaction, Transfer


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
	list_display = ("name", "workspace", "kind", "opening_balance", "is_active")
	list_filter = ("kind", "is_active")
	search_fields = ("name", "workspace__name")

	def get_readonly_fields(self, request, obj=None):
		return ("opening_balance",) if obj else ()


admin.site.register(Category)


class ImmutableFinancialAdmin(admin.ModelAdmin):
	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return False

	def has_delete_permission(self, request, obj=None):
		return False


admin.site.register(Transaction, ImmutableFinancialAdmin)
admin.site.register(Transfer, ImmutableFinancialAdmin)
admin.site.register(LedgerEntry, ImmutableFinancialAdmin)
admin.site.register(LedgerReversal, ImmutableFinancialAdmin)
admin.site.register(AuditEvent, ImmutableFinancialAdmin)