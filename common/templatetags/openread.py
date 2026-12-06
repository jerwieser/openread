from django import forms, template

from common.languages import language_name

register = template.Library()


@register.filter
def language(code: str) -> str:
    return language_name(code or "")


@register.filter
def bootstrap(field):
    """Render a bound field with Bootstrap's form classes."""
    widget = field.field.widget
    css = "check" if isinstance(widget, forms.CheckboxInput) else "form-control"
    return field.as_widget(attrs={**widget.attrs, "class": css})
