from django import forms

from crawler_engine.safety import CrawlSafetyError, MAX_DEPTH_LIMIT, MAX_PAGES_LIMIT, validate_url_for_mode
from crawler_engine.url_utils import extract_hostname

from .models import CrawlRun, Website


class WebsiteForm(forms.ModelForm):
    class Meta:
        model = Website
        fields = ['name', 'start_url']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Example Domain or University Portal',
            }),
            'start_url': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'https://example.com',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        start_url = cleaned_data.get('start_url')

        if start_url:
            try:
                normalized = validate_url_for_mode(start_url, 'public', check_dns=True)
            except CrawlSafetyError as exc:
                self.add_error('start_url', str(exc))
            else:
                cleaned_data['start_url'] = normalized
                cleaned_data['allowed_host'] = extract_hostname(normalized)
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.analysis_mode = 'public'
        instance.allowed_host = self.cleaned_data.get('allowed_host') or extract_hostname(instance.start_url)
        if commit:
            instance.save()
        return instance


class CrawlRunForm(forms.ModelForm):
    max_pages = forms.IntegerField(
        min_value=1,
        max_value=MAX_PAGES_LIMIT,
        initial=50,
        widget=forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'style': 'width: 90px;'}),
    )
    max_depth = forms.IntegerField(
        min_value=0,
        max_value=MAX_DEPTH_LIMIT,
        initial=2,
        widget=forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'style': 'width: 80px;'}),
    )
    skip_query_urls = forms.BooleanField(
        required=False,
        initial=True,
    )

    class Meta:
        model = CrawlRun
        fields = ['max_pages', 'max_depth', 'skip_query_urls']
