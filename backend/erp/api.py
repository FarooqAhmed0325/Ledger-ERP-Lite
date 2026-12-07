"""Explicit, versioned JSON presentation contract. No HTML/template rendering.

Authorization and validation remain in views/forms/services. Model serialization
is allowlisted so adding a model field cannot accidentally disclose a secret.
"""
import datetime
import logging
from decimal import Decimal
from django import forms
from django.contrib.messages import get_messages
from django.core.paginator import Page
from django.db.models import Model, QuerySet
from django.forms.formsets import BaseFormSet
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils.functional import Promise

FIELDS = {
    'User': 'email first_name last_name is_superuser must_change_password',
    'Company': 'name code address email phone tax_number currency timezone financial_year_month opening_date document_prefixes approval_threshold active demo',
    'Branch': 'name active', 'Warehouse': 'name active branch',
    'Membership': 'user company role active permissions expires_at',
    'Account': 'code name kind control cash active',
    'Party': 'kind name email phone address tax_number terms_days credit_limit active',
    'TaxCode': 'name rate inclusive recoverable active',
    'Product': 'sku name category unit barcode sale_price reorder_level tax active',
    'Period': 'name start end closed',
    'Document': 'kind number date due_date party branch warehouse destination source cash_account status reference supplier_invoice notes reason net tax_total total version created_by approved_by approved_at posted_at created_at updated_at',
    'DocumentLine': 'product account source_line description quantity unit_price discount tax_rate tax_inclusive net tax_total total debit credit',
    'Journal': 'document date reversal', 'JournalLine': 'journal account party debit credit memo',
    'StockBalance': 'warehouse product quantity value last_date average_cost',
    'StockMovement': 'document warehouse product date quantity value reversal',
    'Allocation': 'payment invoice amount date',
    'Audit': 'actor action object_type object_id detail created_at',
    'Notification': 'key title url active created_at',
    'Attachment': 'filename content_type created_at',
    'BankStatementRow': 'account date reference amount match',
    'MFAProfile': 'confirmed',
}

def encode(value, depth=0):
    if value is None or isinstance(value, (str, int, float, bool)): return value
    if isinstance(value, (Decimal, Promise)): return str(value)
    if isinstance(value, (datetime.date, datetime.datetime)): return value.isoformat()
    if isinstance(value, Page):
        return {'items': encode(list(value.object_list)), 'number': value.number,
                'pages': value.paginator.num_pages, 'total': value.paginator.count,
                'has_next': value.has_next(), 'has_previous': value.has_previous()}
    if isinstance(value, forms.BaseForm): return form_schema(value)
    if isinstance(value, BaseFormSet):
        return {'prefix': value.prefix, 'forms': [form_schema(f) for f in value],
                'empty_form': form_schema(value.empty_form), 'initial': value.initial_form_count(),
                'maximum': value.max_num, 'errors': list(value.non_form_errors())}
    if isinstance(value, Model):
        name = value._meta.object_name
        if name not in FIELDS: raise TypeError(f'No public serializer for {name}')
        result = {'id': value.pk, 'label': str(value)}
        if depth > 2: return result
        for field in FIELDS[name].split(): result[field] = encode(getattr(value, field), depth+1)
        for field in ('status', 'kind', 'role'):
            method = getattr(value, f'get_{field}_display', None)
            if method: result[field+'_label'] = method()
        return result
    if isinstance(value, dict): return {str(k): encode(v, depth) for k,v in value.items()}
    if isinstance(value, (list, tuple, set, QuerySet)): return [encode(v, depth) for v in value]
    raise TypeError(f'Unsupported public value: {type(value).__name__}')

def form_schema(form):
    fields = []
    for name, field in form.fields.items():
        bound = form[name]; widget = field.widget
        kind = 'text'
        if widget.is_hidden: kind = 'hidden'
        elif isinstance(widget, forms.PasswordInput): kind = 'password'
        elif isinstance(widget, forms.Textarea): kind = 'textarea'
        elif isinstance(field, forms.BooleanField): kind = 'checkbox'
        elif isinstance(field, forms.MultipleChoiceField): kind = 'multiselect'
        elif isinstance(field, forms.ChoiceField): kind = 'select'
        elif isinstance(field, forms.DateField): kind = 'date'
        elif isinstance(field, (forms.DecimalField, forms.IntegerField)): kind = 'number'
        elif isinstance(field, forms.EmailField): kind = 'email'
        value = '' if kind == 'password' else bound.value()
        if isinstance(value, QuerySet): value = list(value.values_list('pk', flat=True))
        if isinstance(value, Model): value = value.pk
        # ModelChoiceField inherits ChoiceField; choices were already tenant scoped by the form.
        choices = [{'value': str(k), 'label': str(v)} for k,v in field.choices] if hasattr(field, 'choices') else []
        attrs = {('maxLength' if k == 'maxlength' else k):v for k,v in widget.attrs.items() if k in ('min','max','step','maxlength','rows')}
        if getattr(field, 'max_length', None): attrs['maxLength'] = field.max_length
        if getattr(field, 'min_value', None) is not None: attrs['min'] = str(field.min_value)
        if getattr(field, 'max_value', None) is not None: attrs['max'] = str(field.max_value)
        if kind == 'number': attrs.setdefault('step', '1' if isinstance(field, forms.IntegerField) else 'any')
        fields.append({'name': bound.html_name, 'key': name, 'label': str(bound.label or name),
                       'type': kind, 'required': field.required, 'disabled': field.disabled,
                       'value': encode(value), 'choices': choices, 'help': str(field.help_text),
                       'errors': list(bound.errors), 'attrs': attrs})
    return {'fields': fields, 'errors': list(form.non_field_errors())}

def flashes(request):
    return [{'level': m.tags, 'text': str(m)} for m in get_messages(request)]

def render_api(request, template, context=None, status=200, **kwargs):
    from .context import workspace
    from .permissions import ROLE_PERMISSIONS, kind_permission, permits
    payload = dict(context or {})
    shell = workspace(request)
    member = getattr(request, 'member', None)
    shell['user'] = request.user if request.user.is_authenticated else None
    shell['permissions'] = sorted(ROLE_PERMISSIONS.get(member.role, set()) | set(member.permissions)) if member else []
    doc = payload.get('doc')
    if doc:
        payload['can_write'] = permits(member, kind_permission(doc.kind, True))
    if request.method == 'POST':
        invalid = any(isinstance(v, (forms.BaseForm, BaseFormSet)) and v.is_bound and not v.is_valid() for v in payload.values())
        if invalid: status = 422
    response = JsonResponse({'api_version': 1, 'view': template.rsplit('/',1)[-1].replace('.html',''),
        'data': encode(payload), 'session': encode(shell), 'csrf_token': get_token(request),
        'messages': flashes(request)}, status=status, json_dumps_params={'ensure_ascii':False})
    response['Cache-Control'] = 'private, no-store'
    return response

def error_response(message, status):
    return JsonResponse({'error': message}, status=status)

def csrf_failure(request, reason=''): return error_response('Security token or request origin is invalid. Reload the page and try again.',403)
def bad_request(request, exception=None): return error_response('Invalid request.',400)
def forbidden(request, exception=None): return error_response('You do not have permission for this action.',403)
def not_found(request, exception=None): return error_response('Record or endpoint unavailable.',404)
def server_error(request): return error_response('The request could not be completed. Try again or contact the administrator.',500)

class ApiBoundaryMiddleware:
    def __init__(self, get_response): self.get_response = get_response
    def __call__(self, request):
        if request.method not in ('GET','HEAD','POST','OPTIONS'):
            response = error_response('Method not allowed.',405); response['Allow']='GET, HEAD, POST, OPTIONS'; return response
        if request.method == 'POST' and request.user.is_authenticated and request.path.startswith(('/security/', '/team/', '/platform/')):
            from .security import check_throttle, client_ip
            if not check_throttle('sensitive', str(request.user.pk), client_ip(request), failed=True):
                response = error_response('Too many sensitive account changes. Try again in 15 minutes.',429)
                response['Retry-After'] = '900'
                return response
        response = self.get_response(request)
        # HTTP redirects remain useful for clients; attach messages on the next GET.
        if response.status_code >= 400 and response.get('Content-Type','').startswith('text/html'):
            return error_response({400:'Invalid request.',403:'Permission denied.',404:'Record unavailable.',405:'Method not allowed.'}.get(response.status_code,'Request failed.'),response.status_code)
        return response
