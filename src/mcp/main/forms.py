from markupsafe import Markup
from wtforms.widgets import html_params

_OUTER = Markup("<div {attrs}>{choices}</div>")
_CHOICE = Markup('<div class="form-check-inline col-md-3">'
                 '<label class="form-check-label" for="{choice_id}">'
                 '<input class="form-check-input" {attrs}>{label}'
                 "</label></div>")


def select_multi_checkbox(field, div_class="", **kwargs):
    """Render a SelectMultipleField as a row of Bootstrap inline checkboxes.

    Every value is escaped by ``Markup.format`` / ``html_params``.
    """
    kwargs.setdefault("type", "checkbox")
    field_id = kwargs.pop("id", field.id)
    choices = []
    for value, label, checked, *_render_kw in field.iter_choices():
        choice_id = f"{field_id}-{value}"
        options = dict(kwargs, name=field.name, value=value, id=choice_id, checked=bool(checked))
        choices.append(_CHOICE.format(choice_id=choice_id, attrs=html_params(**options), label=label))
    return _OUTER.format(attrs=html_params(id=field_id, class_=div_class), choices=Markup("").join(choices))
