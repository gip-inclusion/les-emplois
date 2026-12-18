import phonenumbers
from django.conf import settings
from django.forms.fields import ChoiceField
from phonenumber_field.formfields import SplitPhoneNumberField
from phonenumber_field.phonenumber import PhoneNumber, to_python
from phonenumber_field.widgets import PhoneNumberPrefixWidget


class NationalPhoneNumberPrefixWidget(PhoneNumberPrefixWidget):
    template_name = "utils/widgets/phone_number_prefix_widget.html"
    use_fieldset = True

    def __init__(self, widgets, attrs=None):
        super().__init__(widgets, attrs)
        self.widgets[0].attrs.setdefault("aria-label", "Indicatif téléphonique")

    def id_for_label(self, id_):
        # Label the number input (as the prefix select has its own `aria-label`).
        return f"{id_}_1"

    def decompress(self, value):
        parsed_value = to_python(value)  # Handle str values
        if isinstance(parsed_value, PhoneNumber) and parsed_value.is_valid():
            # Use as_national to display pretty looking numbers
            return [phonenumbers.region_code_for_number(parsed_value), parsed_value.as_national]
        # Unparsable legacy data: display it as is, so the user can fix it.
        return [settings.PHONENUMBER_DEFAULT_REGION, value or None]

    def value_from_datadict(self, data, files, name):
        # Also accept value under the field name: useful for wizards that "repost" previous steps
        # values.
        if name in data and not any(f"{name}{suffix}" in data for suffix in self.widgets_names):
            # data[name] is expected to be in international format enabling the region field to be ignored
            return [settings.PHONENUMBER_DEFAULT_REGION, data[name]]
        return super().value_from_datadict(data, files, name)


PHONE_PREFIX_CHOICES = [
    ("FR", "France métropolitaine (+33)"),
    ("GP", "Guadeloupe (+590)"),
    ("MQ", "Martinique (+596)"),
    ("GF", "Guyane (+594)"),
    ("RE", "La Réunion (+262)"),
    ("YT", "Mayotte (+262)"),
    ("BL", "Saint-Barthélemy (+590)"),
    ("MF", "Saint-Martin (+590)"),
    ("PM", "Saint-Pierre-et-Miquelon (+508)"),
    ("NC", "Nouvelle-Calédonie (+687)"),
    ("PF", "Polynésie française (+689)"),
    ("WF", "Wallis-et-Futuna (+681)"),
]


class CustomSplitPhoneNumberField(SplitPhoneNumberField):
    # Customization that:
    # - allows to use this field without babel library installed
    # - tweaks the number display to use the national one
    widget = NationalPhoneNumberPrefixWidget

    def prefix_field(self):
        return ChoiceField(choices=PHONE_PREFIX_CHOICES)

    def clean(self, value):
        cleaned_value = super().clean(value)
        if cleaned_value:
            return cleaned_value.as_international
        return cleaned_value
