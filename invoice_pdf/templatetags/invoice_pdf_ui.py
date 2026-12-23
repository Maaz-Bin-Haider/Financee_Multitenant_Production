from django import template
from django.template.loader import render_to_string

from invoice_pdf.notes import notes_on, pdf_settings
from invoice_pdf.views import can_manage

register = template.Library()


@register.simple_tag(takes_context=True)
def invoice_pdf_sale_notes(context):
    """On the sale screen: the note for the PDF and the ready texts to tick. Nothing at all for a company
    whose invoices print none."""
    request = context.get("request")
    if request is None or not notes_on(request):
        return ""
    texts = pdf_settings()["texts"]
    return render_to_string("invoice_pdf/sale_notes.html", {
        "page_data": {"texts": texts}, "add_in_settings": not texts and can_manage(request)}, request=request)


@register.simple_tag(takes_context=True)
def invoice_pdf_settings(context):
    """On the Settings page: the company's lines and ready texts, for users who may change them."""
    request = context.get("request")
    if request is None or not can_manage(request):
        return ""
    return render_to_string("invoice_pdf/settings_card.html", {
        "company_name": request.tenant_company.name, "with_texts": notes_on(request),
        "page_data": pdf_settings()}, request=request)
