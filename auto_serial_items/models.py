from django.db import models

# No models. Like every other business app here, the items a company keeps by
# quantity live in its tenant schema -- the auto_serial_items tables created by
# tenancy/sql/add_auto_serial_items.sql -- and are reached only through stored
# functions.
