# No models. What a company prints on a sale invoice lives in its own tenant
# schema -- the invoice_pdf tables created by tenancy/sql/add_invoice_pdf.sql --
# and is reached only through stored functions. This module exists so that
# Django sends the app its post_migrate signal, which seeds the permission.
