from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from .models import Worker, Attendance
from .forms import WorkerForm, AttendanceForm
from accounts.permissions import role_required, SITE_STAFF


@login_required
def worker_list(request):
    workers = Worker.objects.select_related('project').all()
    return render(request, 'labour/worker_list.html', {'workers': workers})


@role_required(*SITE_STAFF)
def worker_create(request):
    if request.method == 'POST':
        form = WorkerForm(request.POST)
        if form.is_valid():
            worker = form.save()
            messages.success(request, f'Worker {worker.name} added.')
            return redirect('labour:worker_list')
    else:
        form = WorkerForm()
    return render(request, 'labour/worker_form.html', {'form': form, 'title': 'Add Worker'})


@role_required(*SITE_STAFF)
def worker_edit(request, pk):
    worker = get_object_or_404(Worker, pk=pk)
    if request.method == 'POST':
        form = WorkerForm(request.POST, instance=worker)
        if form.is_valid():
            form.save()
            messages.success(request, 'Worker updated.')
            return redirect('labour:worker_list')
    else:
        form = WorkerForm(instance=worker)
    return render(request, 'labour/worker_form.html', {'form': form, 'title': 'Edit Worker'})


@login_required
def attendance_list(request):
    attendances = Attendance.objects.select_related('worker', 'project').all()
    return render(request, 'labour/attendance_list.html', {'attendances': attendances})


@role_required(*SITE_STAFF)
def attendance_create(request):
    if request.method == 'POST':
        form = AttendanceForm(request.POST)
        if form.is_valid():
            attendance = form.save()
            messages.success(request, f'Attendance recorded. Salary: {attendance.salary_amount}')
            return redirect('labour:attendance_list')
    else:
        form = AttendanceForm()
    return render(request, 'labour/attendance_form.html', {'form': form})
