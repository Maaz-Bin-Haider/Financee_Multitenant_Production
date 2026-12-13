from django.db import models

# No models. Like every other business app here, stock locations live in each
# tenant schema -- the stock_location tables created by
# tenancy/sql/add_stock_locations.sql -- and are reached only through stored
# functions. This module exists so that Django sends the app its post_migrate
# signal, which seeds the permissions.
