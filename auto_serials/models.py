from django.db import models

# No models. Like every other business app here, automatic serials live in each
# tenant schema -- the auto_serial tables created by
# tenancy/sql/add_auto_serials.sql -- and are reached only through stored
# functions.
