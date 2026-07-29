from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404

from .forms import BuildProLoginForm, StaffCreationForm, ProfileUpdateForm
from .models import User, AuditLog
from .permissions import role_required, ADMIN_ONLY


class BuildProLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = BuildProLoginForm
    redirect_authenticated_user = True


@login_required
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('accounts:login')


@login_required
def profile_view(request):
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated successfully.')
            return redirect('accounts:profile')
    else:
        form = ProfileUpdateForm(instance=request.user)
    return render(request, 'accounts/profile.html', {'form': form})


@role_required(*ADMIN_ONLY)
def user_list(request):
    users = User.objects.all().order_by('-created_at')
    return render(request, 'accounts/user_list.html', {'users': users})


@role_required(*ADMIN_ONLY)
def user_create(request):
    if request.method == 'POST':
        form = StaffCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            AuditLog.objects.create(
                user=request.user, action='Created staff user',
                model_name='User', object_id=str(user.id),
                details=f'Created {user.username} with role {user.role}'
            )
            messages.success(request, f'User {user.username} created.')
            return redirect('accounts:user_list')
    else:
        form = StaffCreationForm()
    return render(request, 'accounts/user_form.html', {'form': form})


@role_required(*ADMIN_ONLY)
def user_toggle_active(request, pk):
    user = get_object_or_404(User, pk=pk)
    user.is_active = not user.is_active
    user.save()
    AuditLog.objects.create(
        user=request.user, action='Toggled user active status',
        model_name='User', object_id=str(user.id),
        details=f'{user.username} is_active={user.is_active}'
    )
    messages.success(request, f"{user.username} is now {'active' if user.is_active else 'inactive'}.")
    return redirect('accounts:user_list')


@role_required(*ADMIN_ONLY)
def audit_log_view(request):
    logs = AuditLog.objects.select_related('user').all()[:200]
    return render(request, 'accounts/audit_log.html', {'logs': logs})
