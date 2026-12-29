from django.contrib import admin

from .models import ContactMessage


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ('subject', 'name', 'email', 'phone', 'is_resolved', 'created_at')
    list_filter = ('is_resolved', 'created_at')
    list_editable = ('is_resolved',)
    search_fields = ('name', 'email', 'subject', 'message')
    readonly_fields = ('created_at',)
