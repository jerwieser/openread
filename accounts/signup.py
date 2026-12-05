"""The extra signup form allauth mixes in.

This module must not import allauth's forms. allauth loads it while its own
form module is still being defined.
"""

from django import forms


class SignupExtraForm(forms.Form):
    name = forms.CharField(max_length=100, label="Name")

    def signup(self, request, user) -> None:
        from messaging.services import welcome_reader

        welcome_reader(user=user)
