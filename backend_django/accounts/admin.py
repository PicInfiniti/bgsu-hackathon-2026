"""Django admin, for coaches (and superusers) only. Players can never open it.
Password hashes are never shown; emails and names are decrypted for display only."""
from django.contrib import admin

from .models import Invite, Team, User


class CoachAdminSite(admin.AdminSite):
    site_header = 'Falcon Follow-up admin'
    site_title = 'Falcon admin'

    def has_permission(self, request):
        u = request.user
        return bool(u.is_active and u.is_authenticated and (u.is_superuser or (u.role == 'coach' and u.is_staff)))


coach_admin = CoachAdminSite(name='coach_admin')


@admin.register(User, site=coach_admin)
class UserAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'role', 'player_id', 'team', 'is_active')
    list_filter = ('role', 'is_active')
    fields = ('email', 'name', 'role', 'player_id', 'team', 'is_active', 'is_staff', 'date_joined', 'last_login')
    readonly_fields = ('date_joined', 'last_login')  # no password field at all

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser  # players are made inactive, not deleted


@admin.register(Invite, site=coach_admin)
class InviteAdmin(admin.ModelAdmin):
    list_display = ('code', 'player_id', 'created_at', 'expires_at', 'revoked', 'used_by')
    readonly_fields = ('code', 'created_at', 'used_by')


coach_admin.register(Team)
