from django import forms

from accounts.forms import style_fields
from reflections.models import Reflection


class ReflectionForm(forms.Form):
    work = forms.CharField(max_length=200, label="Book")
    title = forms.CharField(max_length=200)
    body = forms.CharField(max_length=20_000, widget=forms.Textarea(attrs={"rows": 14}), label="Text")
    status = forms.ChoiceField(choices=Reflection.Status.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)

    def clean_title(self) -> str:
        title = self.cleaned_data["title"].strip()
        if not title:
            raise forms.ValidationError("Give the reflection a title.")
        return title

    def clean_body(self) -> str:
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write something.")
        return body
