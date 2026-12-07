from django.urls import path
from django.http import JsonResponse
from django.db import connection
from erp import views as v,report_views as r
from erp import api
handler400 = api.bad_request
handler403 = api.forbidden
handler404 = api.not_found
handler500 = api.server_error

def health(request):
    return JsonResponse({"status":"ok"})

def ready(request):
    try:
        with connection.cursor() as cursor: cursor.execute("SELECT 1")
        return JsonResponse({"status":"ready"})
    except Exception:
        return JsonResponse({"status":"unavailable"},status=503)

urlpatterns=[
    path("health/",health),path("ready/",ready),
    path("",v.dashboard,name="dashboard"),path("login/",v.sign_in,name="login"),path("logout/",v.sign_out,name="logout"),
    path("mfa/",v.mfa_verify,name="mfa_verify"),path("security/",v.security,name="security"),
    path("switch-company/",v.switch_company,name="switch_company"),path("platform/",v.platform,name="platform"),
    path("sales/",v.document_list,{"group":"sales"},name="sales"),path("purchases/",v.document_list,{"group":"purchases"},name="purchases"),
    path("documents/new/<str:kind>/",v.document_editor,name="document_new"),
    path("documents/<int:pk>/",v.document_detail,name="document_detail"),
    path("documents/<int:pk>/edit/",v.document_editor,name="document_edit"),
    path("documents/<int:pk>/action/",v.document_action,name="document_action"),
    path("documents/<int:pk>/allocate/",v.allocation_view,name="allocate"),
    path("documents/<int:pk>/print/",r.document_print,name="document_print"),
    path("documents/<int:pk>/attach/",v.attachment_upload,name="attachment_upload"),
    path("attachments/<int:pk>/",v.attachment_download,name="attachment_download"),
    path("masters/<str:key>/",v.master_list,name="master_list"),
    path("masters/<str:key>/new/",v.master_edit,name="master_new"),
    path("masters/<str:key>/<int:pk>/",v.master_edit,name="master_edit"),
    path("imports/<str:key>/",r.import_master,name="import_master"),
    path("inventory/",v.inventory,name="inventory"),path("accounting/",v.accounting,name="accounting"),
    path("periods/<int:pk>/action/",v.period_action,name="period_action"),
    path("accounting/reconcile/",r.bank_reconciliation,name="reconcile"),
    path("reports/",r.reports,name="reports"),path("reports/<str:key>/",r.report_detail,name="report_detail"),
    path("statements/<int:pk>/",r.party_statement,name="statement"),
    path("approvals/",v.approvals,name="approvals"),path("audit/",v.audit_log,name="audit"),
    path("notifications/",v.notifications,name="notifications"),path("settings/",v.company_settings,name="settings"),
    path("company-logo/",v.company_logo,name="company_logo"),path("team/",v.team,name="team"),
    path("team/new/",v.team_edit,name="team_new"),path("team/<int:pk>/",v.team_edit,name="team_edit"),
    path("search/",v.search,name="search"),path("help/",v.help_page,name="help"),
]
