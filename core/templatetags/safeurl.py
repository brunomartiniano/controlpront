from django import template
from django.urls import reverse, NoReverseMatch

register = template.Library()

@register.simple_tag
def url_or(viewname, fallback='/', *args, **kwargs):
    try:
        return reverse(viewname, args=args, kwargs=kwargs)
    except NoReverseMatch:
        if ':' in viewname and not viewname.startswith('core:'):
            try:
                return reverse(f'core:{viewname}', args=args, kwargs=kwargs)
            except NoReverseMatch:
                pass
        return fallback
