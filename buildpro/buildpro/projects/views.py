from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q

from .models import Project
from .forms import ProjectForm
from accounts.permissions import role_required, MANAGEMENT


@login_required
def project_list(request):
    query = request.GET.get('q', '')
    status = request.GET.get('status', '')
    projects = Project.objects.select_related('customer').all()
    if query:
        projects = projects.filter(
            Q(project_name__icontains=query) | Q(project_code__icontains=query) |
            Q(site_location__icontains=query) | Q(customer__name__icontains=query)
        )
    if status:
        projects = projects.filter(status=status)
    return render(request, 'projects/project_list.html', {
        'projects': projects, 'query': query, 'status': status,
        'status_choices': Project.Status.choices,
    })


@login_required
def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk)
    return render(request, 'projects/project_detail.html', {'project': project})


@role_required(*MANAGEMENT)
def project_create(request):
    if request.method == 'POST':
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save()
            messages.success(request, f'Project {project.project_name} created. Total cost: {project.total_cost}')
            return redirect('projects:detail', pk=project.pk)
    else:
        form = ProjectForm()
    return render(request, 'projects/project_form.html', {'form': form, 'title': 'Create Project'})


@role_required(*MANAGEMENT)
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, 'Project updated.')
            return redirect('projects:detail', pk=project.pk)
    else:
        form = ProjectForm(instance=project)
    return render(request, 'projects/project_form.html', {'form': form, 'title': 'Edit Project'})


@role_required(*MANAGEMENT)
def project_delete(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if request.method == 'POST':
        project.delete()
        messages.success(request, 'Project deleted.')
        return redirect('projects:list')
    return render(request, 'projects/project_confirm_delete.html', {'project': project})
