from django import forms
from .models import Project


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ['customer', 'project_name', 'site_location', 'start_date', 'completion_date',
                   'total_sqft', 'rate_per_sqft', 'estimated_budget', 'status', 'gst_percentage', 'notes']
        widgets = {
            'customer': forms.Select(attrs={'class': 'form-select'}),
            'project_name': forms.TextInput(attrs={'class': 'form-control'}),
            'site_location': forms.TextInput(attrs={'class': 'form-control'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'completion_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'total_sqft': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'rate_per_sqft': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'estimated_budget': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'gst_percentage': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
