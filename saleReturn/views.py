from django.utils.translation import gettext
# from django.shortcuts import render,redirect

import logging
logger = logging.getLogger(__name__)
# from django.db import connection
# from django.http import JsonResponse
# import json
# from datetime import datetime, date
# from django.contrib import messages
# from django.contrib.auth.decorators import login_required

# # Create your views here.

# @login_required
# def createSaleReturn(request):
#     if not request.user.has_perm("auth.view_sale_return"):
#         messages.error(request, "You do not have permission to View Sale Return")
#         return redirect("home:home")
    
#     if request.method == "POST":
#         try:
#             data = json.loads(request.body)
#             action = data.get("action")
#             sale_return_ID = data.get("return_id")
#             if sale_return_ID:
#                 sale_return_ID = int(sale_return_ID)
#         except json.JSONDecodeError:
#             return JsonResponse({"success": False, "message": "Invalid JSON"})
        
#         # New or Update Sale Return
#         if action == "submit":
            
#             # Validating provided data
#             try:
#                 # Validating Party name
#                 try:
#                     with connection.cursor() as cursor:
#                         cursor.execute("SELECT 1 FROM Parties WHERE UPPER(party_name) = %s",[data.get("party_name").upper()])
#                         exists = cursor.fetchone()

#                         if not exists:
#                             return JsonResponse({"success": False, "message": f"Party with '{data.get("party_name")}' Not exists!"})
#                 except:
#                     return JsonResponse({"success": False, "message": "Invalid Party-Name"})
                
#                 # Validate sale_return_date (must be in correct date format)
#                 try:
#                     # Adjust format according to your input (e.g. "YYYY-MM-DD")
#                     sale_return_date = datetime.strptime(data.get("return_date"), "%Y-%m-%d").date()

#                     # Future Date Restriction
#                     if sale_return_date > date.today():
#                         return JsonResponse({"success": False, "message": "Sale Return date cannot be in the future."})

#                     # Making Date again Str
#                     sale_return_date = sale_return_date.strftime("%Y-%m-%d")

#                 except (ValueError, TypeError):
#                     return JsonResponse({"success": False, "message": "Invalid date. Please enter a valid date in YYYY-MM-DD format."})
                
#                 # Validate Serial Numbers
#                 try:
#                     for serial in data.get("serials"):
#                         # checking in Current Stock
#                         try:
#                             # Skipping when updating a purchase return invoice
#                             if sale_return_ID:
#                                 with connection.cursor() as cursor:
#                                     cursor.execute("SELECT serial_exists_in_sales_return(%s,%s)",[sale_return_ID,serial])
#                                     exists = cursor.fetchone()

#                                     if exists:
#                                         continue

#                             with connection.cursor() as cursor:
#                                 cursor.execute("SELECT in_stock FROM get_serial_number_details(%s)",[serial])
#                                 exists = cursor.fetchone()
#                                 if exists[0]:
#                                     return JsonResponse({ "success": False, "message":f"The Serial '{serial}' already exists in stock!" })
                                
#                                 cursor.execute("SELECT customer_name FROM get_serial_number_details(%s)",[serial])

#                                 # Validating provided party name for serial with actual party name  
#                                 customer_name = cursor.fetchone()
#                                 if not customer_name[0] == data.get("party_name"):
#                                     return JsonResponse({"success": False, "message": f"The serial number '{serial}' was sold to {customer_name}, not to {data.get('party_name')}."})
#                         except Exception as e:
#                             return JsonResponse({ "success": False, "message":f"The Serial '{serial}' is Invalid!" })
#                 except:
#                     return JsonResponse({"success": False, "message": "Invalid Serial Data!"}) 
                

#                 if not sale_return_ID:
#                     # Executing Create_sale_ return function
#                     try:
#                         if request.user.groups.filter(name="view_only_users").exists():
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Sale Return"
#                             })
                        
#                         #  Access check for Create Sale Return Right
#                         if not request.user.has_perm("auth.create_sale_return"):
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Create Sale Return"
#                             })

#                         json_data = json.dumps(data.get("serials"))
#                         with connection.cursor() as cursor:
#                             # cursor.execute("SELECT create_sale_return(%s,%s)",[data.get('party_name'),json_data])
#                             cursor.execute("SELECT create_sale_return(%s,%s,%s)",[data.get('party_name'),json_data,request.user.id])
#                         return JsonResponse({"success": True, "message": "Sale Return Sucessfull"}) 
#                     except Exception as e:
#                         return JsonResponse({"success": False, "message": f"Unable to Sale Return, Try Again!"}) 
#                 else:
#                     # Executing update_sale_ return function
#                     try:
#                         if request.user.groups.filter(name="view_only_users").exists():
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Update Sale Return"
#                             })
                        
#                         #  Access check for Update Sale Return Right
#                         if not request.user.has_perm("auth.update_sale_return"):
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Update Sale Return"
#                             })

#                         json_data = json.dumps(data.get("serials"))
#                         with connection.cursor() as cursor:
#                             cursor.execute("SELECT update_sale_return(%s,%s)",[sale_return_ID,json_data])
#                         return JsonResponse({"success": True, "message": "Sale-Return Updated Sucessfully"}) 
#                     except Exception as e:
#                         return JsonResponse({"success": False, "message": f"Unable to Update Sale-Return, Try Again!"})
#             except:
#                 return JsonResponse({"success": False, "message": f"Invalid Sale-Return Data!"})

#         # Delete Sale Return
#         if action == "delete":
#             if not sale_return_ID:
#                 return JsonResponse({ "success": False, "message":"Navigate to Return Invoice first" })
            
#             try:
#                 if request.user.groups.filter(name="view_only_users").exists():
#                     return JsonResponse({
#                         "status": "error",
#                         "message": "You do not have permission to Delete Sale Return"
#                     })
                
#                  #  Access check for Delete Sale Return Right
#                 if not request.user.has_perm("auth.delete_sale_return"):
#                     return JsonResponse({
#                         "status": "error",
#                         "message": "You do not have permission to Delete Sale Return"
#                     })

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT delete_sale_return(%s)",[sale_return_ID])
#                     return JsonResponse({"success": True, "message": "Deleted Successfully"})
#             except Exception:
#                 return JsonResponse({"success": False, "message": "Unable to delete this Sale-Return! Try Again.."})


#     return render(request,'sale_return_templates/sale_return_template.html')

# @login_required
# def sale_return_lookup(request,serial:str):

#     #validating Serial Number
#     try:
#         serial = str(serial)
#     except:
#         return JsonResponse({ "success": False, "message":"Invalid Serial Number" })
    
#     # checking in Current Stock
#     try:
#         with connection.cursor() as cursor:
#             cursor.execute("SELECT in_stock FROM get_serial_number_details(%s)",[serial])
#             exists = cursor.fetchone()
#             if exists[0]:
#                 return JsonResponse({ "success": False, "message":f"The Serial '{serial}' already exists in stock!" })
            
#             cursor.execute("SELECT item_name,sold_price FROM get_serial_number_details(%s)",[serial])
#             item = cursor.fetchall()
#     except Exception as e:
#         return JsonResponse({ "success": False, "message":f"The Serial '{serial}' is Invalid!" })
    
#     return JsonResponse({ "success": True, "item_name": item[0][0], "item_price": item[0][1]})

# @login_required  
# def get_sale_return(request):
#     action = request.GET.get("action")
#     current_id = request.GET.get("current_id")
#     try:
#         if action == "previous":
            
#             if not current_id:
                
#                 # getting and  previous sale return ID
#                 try:
#                     with connection.cursor() as cursor:
#                         cursor.execute("SELECT get_last_sales_return_id()")
#                         last_sale_return = cursor.fetchone()
                        
#                         if not last_sale_return or not last_sale_return[0]:
#                             return JsonResponse({"success": False, "message": "No Last Sale-Return!"})
                        
#                         try:
#                             last_sale_return = last_sale_return[0]
    
#                             current_id = int(last_sale_return) + 1
#                         except:
#                             return JsonResponse({"success": False, "message": "Invalid Last Sale-Return data!"})
#                 except:
#                     return JsonResponse({"success": False, "message": "Data base Connection Error While getting Previous Sale-Return!"})
    
#             # Validating Current sale-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "Invalid Previous Sale-Return ID!"})
            
#             # Fetching Previous Sale-return data from DB
#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_previous_sales_return(%s)",[current_id])
#                     result_data = cursor.fetchone()
                 
#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Previous Sale-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Previous Sale-Return!"})
#         elif action == "next":
#             # Validating Current sale-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "No Next Sale-Return Found"})
            
#             # Fetching Next sale-return data from DB
#             try:

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_next_sales_return(%s)",[current_id])
#                     result_data = cursor.fetchone()

#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Next Sale-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Next Sale-Return!"})
            
#         elif action == "current": # If no action is provided means we have to fetch current sale-return ID
            
#             # Validating Current sale-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "No Sale-Return Found"})
            
#             # Fetching Next sale-return data from DB
#             try:

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_current_sales_return(%s)",[current_id])
#                     result_data = cursor.fetchone()

#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Sale-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Next Sale-Return!"})
#         else:
#             pass
#     except:
#         return JsonResponse({"success": False, "message": "Data base Error!"})
    
#     # Sending to frontend
#     try:
        
#         return JsonResponse(result_data[0],safe=False)
#     except Exception:
#         return JsonResponse({"success": False, "message": "Invalid sale-return data format."})
    

# @login_required
# def get_sale_return_summary(request):
#     try:
#         from_date_str = request.GET.get("from")
#         to_date_str = request.GET.get("to")

#         # if user want sale summary in specific dates
#         if from_date_str or to_date_str:
#             # Validating Dates (must be in correct date format)
#             try:
#                 # Adjust format according to your input (e.g. "YYYY-MM-DD")
#                 from_date = datetime.strptime(from_date_str, "%Y-%m-%d").date()
#                 to_date = datetime.strptime(to_date_str, "%Y-%m-%d").date()

#                 # Future Date Restriction
#                 if from_date > date.today() or to_date > date.today():
#                     return JsonResponse({"success": False, "message": "Dates can't be in Future"})

#                 # Making Date again Str
#                 from_date = from_date.strftime("%Y-%m-%d")
#                 to_date = to_date.strftime("%Y-%m-%d")

#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "Invalid date. Please enter a valid date in YYYY-MM-DD format."})
            
#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_sales_return_summary(%s, %s)",[from_date,to_date])
#                     result = cursor.fetchone()
                
#                 if not result or not result[0]:
#                     return JsonResponse({"success": False, "message": "No Sale-Return Invoices found in the given date range!"})
#             except:
#                 return JsonResponse({"success": False, "message": "Unable fetch Sale-Return Invoices, Check your Internet Connection!"})
#         # if no date is specified then fetch last 20 sale invoice summary
#         else:

#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_sales_return_summary()")
#                     result = cursor.fetchone()

#                 if not result or not result[0]:
#                     return JsonResponse({"success": False, "message": "No Sale-Return Invoices found"})
#             except Exception as e:
                
#                 return JsonResponse({"success": False, "message": "Unable fetch Sale-Return Invoices, Check your Internet Connection!"})
        
#         # now sending to frontend

#         try:
#             return JsonResponse(result[0], safe=False)
#         except Exception as e:
            
#             return JsonResponse({"success": False, "message": "Unexpected Error Occured, Please Try again!"})
        

#     except Exception:
#         return JsonResponse({"success": False, "message": "Invalid sale-return data format."})


# from django.shortcuts import render,redirect
# from django.db import connection
# from django.http import JsonResponse
# import json
# from datetime import datetime, date
# from django.contrib import messages
# from django.contrib.auth.decorators import login_required

# # Create your views here.

# @login_required
# def createSaleReturn(request):
#     if not request.user.has_perm("auth.view_sale_return"):
#         messages.error(request, "You do not have permission to View Sale Return")
#         return redirect("home:home")
    
#     if request.method == "POST":
#         try:
#             data = json.loads(request.body)
#             action = data.get("action")
#             sale_return_ID = data.get("return_id")
#             if sale_return_ID:
#                 sale_return_ID = int(sale_return_ID)
#         except json.JSONDecodeError:
#             return JsonResponse({"success": False, "message": "Invalid JSON"})
        
#         # New or Update Sale Return
#         if action == "submit":
            
#             # Validating provided data
#             try:
#                 # Validating Party name
#                 try:
#                     with connection.cursor() as cursor:
#                         cursor.execute("SELECT 1 FROM Parties WHERE UPPER(party_name) = %s",[data.get("party_name").upper()])
#                         exists = cursor.fetchone()

#                         if not exists:
#                             return JsonResponse({"success": False, "message": f"Party with '{data.get("party_name")}' Not exists!"})
#                 except:
#                     return JsonResponse({"success": False, "message": "Invalid Party-Name"})
                
#                 # Validate sale_return_date (must be in correct date format)
#                 try:
#                     # Adjust format according to your input (e.g. "YYYY-MM-DD")
#                     sale_return_date = datetime.strptime(data.get("return_date"), "%Y-%m-%d").date()

#                     # Future Date Restriction
#                     if sale_return_date > date.today():
#                         return JsonResponse({"success": False, "message": "Sale Return date cannot be in the future."})

#                     # Making Date again Str
#                     sale_return_date = sale_return_date.strftime("%Y-%m-%d")

#                 except (ValueError, TypeError):
#                     return JsonResponse({"success": False, "message": "Invalid date. Please enter a valid date in YYYY-MM-DD format."})
                
#                 # Validate Serial Numbers
#                 try:
#                     for serial in data.get("serials"):
#                         # checking in Current Stock
#                         try:
#                             # Skipping when updating a purchase return invoice
#                             if sale_return_ID:
#                                 with connection.cursor() as cursor:
#                                     cursor.execute("SELECT serial_exists_in_sales_return(%s,%s)",[sale_return_ID,serial])
#                                     exists = cursor.fetchone()

#                                     if exists:
#                                         continue

#                             with connection.cursor() as cursor:
#                                 cursor.execute("SELECT in_stock FROM get_serial_number_details(%s)",[serial])
#                                 exists = cursor.fetchone()
#                                 if exists[0]:
#                                     return JsonResponse({ "success": False, "message":f"The Serial '{serial}' already exists in stock!" })
                                
#                                 cursor.execute("SELECT customer_name FROM get_serial_number_details(%s)",[serial])

#                                 # Validating provided party name for serial with actual party name  
#                                 customer_name = cursor.fetchone()
#                                 if not customer_name[0] == data.get("party_name"):
#                                     return JsonResponse({"success": False, "message": f"The serial number '{serial}' was sold to {customer_name}, not to {data.get('party_name')}."})
#                         except Exception as e:
#                             return JsonResponse({ "success": False, "message":f"The Serial '{serial}' is Invalid!" })
#                 except:
#                     return JsonResponse({"success": False, "message": "Invalid Serial Data!"}) 
                

#                 if not sale_return_ID:
#                     # Executing Create_sale_ return function
#                     try:
#                         if request.user.groups.filter(name="view_only_users").exists():
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Sale Return"
#                             })
                        
#                         #  Access check for Create Sale Return Right
#                         if not request.user.has_perm("auth.create_sale_return"):
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Create Sale Return"
#                             })

#                         json_data = json.dumps(data.get("serials"))
#                         with connection.cursor() as cursor:
#                             cursor.execute("SELECT create_sale_return(%s,%s,%s)",[data.get('party_name'),json_data,request.user.id])
#                         return JsonResponse({"success": True, "message": "Sale Return Sucessfull"}) 
#                     except Exception as e:
#                         return JsonResponse({"success": False, "message": f"Unable to Sale Return, Try Again!"}) 
#                 else:
#                     # Executing update_sale_ return function
#                     try:
#                         if request.user.groups.filter(name="view_only_users").exists():
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Update Sale Return"
#                             })
                        
#                         #  Access check for Update Sale Return Right
#                         if not request.user.has_perm("auth.update_sale_return"):
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Update Sale Return"
#                             })

#                         json_data = json.dumps(data.get("serials"))
#                         with connection.cursor() as cursor:
#                             cursor.execute("SELECT update_sale_return(%s,%s)",[sale_return_ID,json_data])
#                         return JsonResponse({"success": True, "message": "Sale-Return Updated Sucessfully"}) 
#                     except Exception as e:
#                         return JsonResponse({"success": False, "message": f"Unable to Update Sale-Return, Try Again!"})
#             except:
#                 return JsonResponse({"success": False, "message": f"Invalid Sale-Return Data!"})

#         # Delete Sale Return
#         if action == "delete":
#             if not sale_return_ID:
#                 return JsonResponse({ "success": False, "message":"Navigate to Return Invoice first" })
            
#             try:
#                 if request.user.groups.filter(name="view_only_users").exists():
#                     return JsonResponse({
#                         "status": "error",
#                         "message": "You do not have permission to Delete Sale Return"
#                     })
                
#                  #  Access check for Delete Sale Return Right
#                 if not request.user.has_perm("auth.delete_sale_return"):
#                     return JsonResponse({
#                         "status": "error",
#                         "message": "You do not have permission to Delete Sale Return"
#                     })

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT delete_sale_return(%s)",[sale_return_ID])
#                     return JsonResponse({"success": True, "message": "Deleted Successfully"})
#             except Exception:
#                 return JsonResponse({"success": False, "message": "Unable to delete this Sale-Return! Try Again.."})


#     return render(request,'sale_return_templates/sale_return_template.html')

# @login_required
# def sale_return_lookup(request,serial:str):

#     #validating Serial Number
#     try:
#         serial = str(serial)
#     except:
#         return JsonResponse({ "success": False, "message":"Invalid Serial Number" })
    
#     # checking in Current Stock
#     try:
#         with connection.cursor() as cursor:
#             cursor.execute("SELECT in_stock FROM get_serial_number_details(%s)",[serial])
#             exists = cursor.fetchone()
#             if exists[0]:
#                 return JsonResponse({ "success": False, "message":f"The Serial '{serial}' already exists in stock!" })
            
#             cursor.execute("SELECT item_name,sold_price FROM get_serial_number_details(%s)",[serial])
#             item = cursor.fetchall()
#     except Exception as e:
#         return JsonResponse({ "success": False, "message":f"The Serial '{serial}' is Invalid!" })
    
#     return JsonResponse({ "success": True, "item_name": item[0][0], "item_price": item[0][1]})

# @login_required  
# def get_sale_return(request):
#     action = request.GET.get("action")
#     current_id = request.GET.get("current_id")
#     try:
#         if action == "previous":
            
#             if not current_id:
                
#                 # getting and  previous sale return ID
#                 try:
#                     with connection.cursor() as cursor:
#                         cursor.execute("SELECT get_last_sales_return_id()")
#                         last_sale_return = cursor.fetchone()
                        
#                         if not last_sale_return or not last_sale_return[0]:
#                             return JsonResponse({"success": False, "message": "No Last Sale-Return!"})
                        
#                         try:
#                             last_sale_return = last_sale_return[0]
    
#                             current_id = int(last_sale_return) + 1
#                         except:
#                             return JsonResponse({"success": False, "message": "Invalid Last Sale-Return data!"})
#                 except:
#                     return JsonResponse({"success": False, "message": "Data base Connection Error While getting Previous Sale-Return!"})
    
#             # Validating Current sale-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "Invalid Previous Sale-Return ID!"})
            
#             # Fetching Previous Sale-return data from DB
#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_previous_sales_return(%s)",[current_id])
#                     result_data = cursor.fetchone()
                 
#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Previous Sale-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Previous Sale-Return!"})
#         elif action == "next":
#             # Validating Current sale-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "No Next Sale-Return Found"})
            
#             # Fetching Next sale-return data from DB
#             try:

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_next_sales_return(%s)",[current_id])
#                     result_data = cursor.fetchone()

#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Next Sale-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Next Sale-Return!"})
            
#         elif action == "current": # If no action is provided means we have to fetch current sale-return ID
            
#             # Validating Current sale-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "No Sale-Return Found"})
            
#             # Fetching Next sale-return data from DB
#             try:

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_current_sales_return(%s)",[current_id])
#                     result_data = cursor.fetchone()

#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Sale-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Next Sale-Return!"})
#         else:
#             pass
#     except:
#         return JsonResponse({"success": False, "message": "Data base Error!"})
    
#     # Sending to frontend
#     try:
        
#         return JsonResponse(result_data[0],safe=False)
#     except Exception:
#         return JsonResponse({"success": False, "message": "Invalid sale-return data format."})
    

# @login_required
# def get_sale_return_summary(request):
#     try:
#         from_date_str = request.GET.get("from")
#         to_date_str = request.GET.get("to")

#         # if user want sale summary in specific dates
#         if from_date_str or to_date_str:
#             # Validating Dates (must be in correct date format)
#             try:
#                 # Adjust format according to your input (e.g. "YYYY-MM-DD")
#                 from_date = datetime.strptime(from_date_str, "%Y-%m-%d").date()
#                 to_date = datetime.strptime(to_date_str, "%Y-%m-%d").date()

#                 # Future Date Restriction
#                 if from_date > date.today() or to_date > date.today():
#                     return JsonResponse({"success": False, "message": "Dates can't be in Future"})

#                 # Making Date again Str
#                 from_date = from_date.strftime("%Y-%m-%d")
#                 to_date = to_date.strftime("%Y-%m-%d")

#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "Invalid date. Please enter a valid date in YYYY-MM-DD format."})
            
#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_sales_return_summary(%s, %s)",[from_date,to_date])
#                     result = cursor.fetchone()
                
#                 if not result or not result[0]:
#                     return JsonResponse({"success": False, "message": "No Sale-Return Invoices found in the given date range!"})
#             except:
#                 return JsonResponse({"success": False, "message": "Unable fetch Sale-Return Invoices, Check your Internet Connection!"})
#         # if no date is specified then fetch last 20 sale invoice summary
#         else:

#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_sales_return_summary()")
#                     result = cursor.fetchone()

#                 if not result or not result[0]:
#                     return JsonResponse({"success": False, "message": "No Sale-Return Invoices found"})
#             except Exception as e:
                
#                 return JsonResponse({"success": False, "message": "Unable fetch Sale-Return Invoices, Check your Internet Connection!"})
        
#         # now sending to frontend

#         try:
#             return JsonResponse(result[0], safe=False)
#         except Exception as e:
            
#             return JsonResponse({"success": False, "message": "Unexpected Error Occured, Please Try again!"})
        

#     except Exception:
#         return JsonResponse({"success": False, "message": "Invalid sale-return data format."})

from django.shortcuts import render,redirect
from django.db import connection, transaction
from django.http import JsonResponse
import json
from datetime import datetime, date
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.views.decorators.cache import never_cache
from attachments.utils import (
    delete_document_attachments,
    parse_json_or_multipart_payload,
    save_document_attachments,
    validate_request_attachments,
)

from financee.entry_dates import too_early
from financee.history import latest_documents
from financee.save_once import save_once
from sale import walk_in
from auto_serials.returns import return_post, return_without_serials
from auto_serials.state import auto_serials_enabled, database_refusal
from auto_serial_items.documents import kept_by_quantity, serial_not_found
from auto_serial_items.returns import check_return, fill_return, return_by_kind


def _return_serials(serials):
    return sorted(str(serial or "").strip().upper() for serial in serials or [])


def _party_changed(return_id, name):
    """A saved return keeps its party: its pieces and its money stand on that party's account."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT p.party_name FROM salesreturns r JOIN parties p ON p.party_id = r.customer_id "
                       "WHERE r.sales_return_id = %s", [return_id])
        saved = cursor.fetchone()
    return bool(saved) and saved[0].strip().upper() != (name or "").strip().upper()


def _sale_return_payload_matches_current(return_id, data, return_date):
    with connection.cursor() as cursor:
        cursor.execute("SELECT get_current_sales_return(%s)", [return_id])
        current = cursor.fetchone()[0]

    if isinstance(current, str):
        current = json.loads(current)
    if not current:
        return False

    current_serials = [item.get("serial_number") for item in current.get("items") or []]
    return (
        (current.get("Customer") or "").strip().upper() == (data.get("party_name") or "").strip().upper()
        and str(current.get("return_date") or "") == str(return_date)
        and (current.get("description") or "").strip() == (data.get("description") or "").strip()
        and _return_serials(current_serials) == _return_serials(data.get("serials"))
    )


@login_required
@never_cache
@save_once
@kept_by_quantity
def createSaleReturn(request):
    from tenancy.capabilities import serial_inventory_view
    return serial_inventory_view(request, _serial_create_sale_return)


def _serial_create_sale_return(request):
    if not request.user.has_perm("auth.view_sale_return"):
        messages.error(request, gettext("You do not have permission to View Sale Return"))
        return redirect("home:home")
    
    if request.method == "POST":
        try:
            data = parse_json_or_multipart_payload(request)
            action = data.get("action")
            sale_return_ID = data.get("return_id")
            if sale_return_ID:
                sale_return_ID = int(sale_return_ID)
        except json.JSONDecodeError:
            return JsonResponse({"success": False, "message": gettext("Invalid JSON")})

        # A company with automatic serials returns by invoice, item and quantity.
        if auto_serials_enabled(request):
            return return_post(request, data, action, sale_return_ID, "sale")
        # A company that keeps some items by quantity: the lines by quantity are read here.
        answer = check_return(request, data, action, sale_return_ID, "sale")
        if answer:
            return answer
        
        if action == "refund_preview":
            if (not request.user.has_perm("auth.create_sale_return")
                    or request.user.groups.filter(name="view_only_users").exists()):
                return JsonResponse({"success": False, "message": gettext("You do not have permission to Create Sale Return")}, status=403)
            serials = data.get("serials")
            if not isinstance(serials, list) or not all(isinstance(serial, str) for serial in serials):
                return JsonResponse({"success": False, "message": gettext("Invalid Serial Data!")}, status=400)
            try:
                return_date = datetime.strptime(data.get("return_date"), "%Y-%m-%d").date()
            except (ValueError, TypeError):
                return JsonResponse({"success": False, "message": gettext("Enter a valid return date.")}, status=400)
            if too_early(return_date):
                return JsonResponse({"success": False, "message": too_early(return_date)}, status=400)
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT walk_in_refund_preview(%s::jsonb, %s)",
                                   [json.dumps([serial.strip() for serial in serials]), return_date])
                    preview = cursor.fetchone()[0]
                if isinstance(preview, str):
                    preview = json.loads(preview)
                return JsonResponse({"success": True, "refund": preview})
            except Exception as exc:
                message = walk_in.database_message(exc)
                if not message:
                    logger.exception("Could not preview walk-in refund")
                return JsonResponse({"success": False, "message": message or gettext("Unable to preview the refund.")}, status=400)

        if action == "save_payment_note":
            if (not request.user.has_perm("auth.update_sale_return")
                    or request.user.groups.filter(name="view_only_users").exists()):
                return JsonResponse({"success": False, "message": gettext("You do not have permission to Update Sale Return")}, status=403)
            try:
                with transaction.atomic(), connection.cursor() as cursor:
                    validate_request_attachments(request)
                    cursor.execute(
                        "UPDATE salesreturns SET description=%s WHERE sales_return_id=%s "
                        "AND EXISTS (SELECT 1 FROM walk_in_sale_refunds WHERE sales_return_id=%s)",
                        [walk_in.optional_text(data.get("description")), sale_return_ID, sale_return_ID],
                    )
                    if not cursor.rowcount:
                        return JsonResponse({"success": False, "message": gettext("No Sale-Return Found")}, status=404)
                    save_document_attachments(request, "sale_return", sale_return_ID)
                return JsonResponse({"success": True, "message": gettext("Return note saved.")})
            except ValidationError as exc:
                return JsonResponse({"success": False, "message": exc.messages[0]}, status=400)

        # New or Update Sale Return
        if action == "submit":
            try:
                validate_request_attachments(request)
            except ValidationError as e:
                return JsonResponse({"success": False, "message": e.messages[0] if hasattr(e, "messages") else str(e)})
            
            # Validating provided data
            try:
                # Validating Party name
                try:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT 1 FROM Parties WHERE UPPER(party_name) = %s",[data.get("party_name").upper()])
                        exists = cursor.fetchone()

                        if not exists:
                            return JsonResponse({"success": False, "message": gettext("Party with '%(value0)s' Not exists!") % {'value0': f"{data.get('party_name')}"}})
                except Exception as e:
                    logger.exception('swallowed exception in %s', __name__)
                    return JsonResponse({"success": False, "message": gettext("Invalid Party-Name")})
                
                # Validate sale_return_date (must be in correct date format)
                try:
                    # Adjust format according to your input (e.g. "YYYY-MM-DD")
                    sale_return_date = datetime.strptime(data.get("return_date"), "%Y-%m-%d").date()

                    # Future Date Restriction
                    if sale_return_date > date.today():
                        return JsonResponse({"success": False, "message": gettext("Sale Return date cannot be in the future.")})
                    if too_early(sale_return_date):
                        return JsonResponse({"success": False, "message": too_early(sale_return_date)})

                    # Making Date again Str
                    sale_return_date = sale_return_date.strftime("%Y-%m-%d")

                except (ValueError, TypeError):
                    return JsonResponse({"success": False, "message": gettext("Invalid date. Please enter a valid date in YYYY-MM-DD format.")})
                
                # Validate Serial Numbers
                try:
                    for serial in data.get("serials"):
                        # checking in Current Stock
                        try:
                            # Skipping when updating a purchase return invoice
                            if sale_return_ID:
                                with connection.cursor() as cursor:
                                    cursor.execute("SELECT serial_exists_in_sales_return(%s,%s)",[sale_return_ID,serial])
                                    exists = cursor.fetchone()

                                    if exists:
                                        continue

                            with connection.cursor() as cursor:
                                cursor.execute("SELECT in_stock FROM get_serial_number_details(%s)",[serial])
                                exists = cursor.fetchone()
                                if exists[0]:
                                    return JsonResponse({ "success": False, "message":gettext("The Serial '%(value0)s' already exists in stock!") % {'value0': f'{serial}'} })
                                
                                cursor.execute("SELECT customer_name FROM get_serial_number_details(%s)",[serial])

                                # Validating provided party name for serial with actual party name  
                                customer_name = cursor.fetchone()
                                if not (customer_name and customer_name[0] == data.get("party_name")):
                                    _sold_to = customer_name[0] if customer_name else "no one"
                                    return JsonResponse({"success": False, "message": gettext("The serial number '%(value0)s' was sold to %(value1)s, not to %(value2)s.") % {'value0': f'{serial}', 'value1': f'{_sold_to}', 'value2': f"{data.get('party_name')}"}})
                        except Exception as e:
                            return JsonResponse({ "success": False, "message":gettext("The Serial '%(value0)s' is Invalid!") % {'value0': f'{serial}'} })
                except Exception as e:
                    logger.exception('swallowed exception in %s', __name__)
                    return JsonResponse({"success": False, "message": gettext("Invalid Serial Data!")})
                
                # The pieces the lines by quantity mean, after the typed serials.
                refusal = fill_return(request, data, sale_return_ID, "sale", sale_return_date)
                if refusal:
                    return refusal

                if not sale_return_ID:
                    # Executing Create_sale_ return function
                    try:
                        if request.user.groups.filter(name="view_only_users").exists():
                            return JsonResponse({
                                "status": "error",
                                "message": gettext("You do not have permission to Sale Return")
                            })
                        
                        #  Access check for Create Sale Return Right
                        if not request.user.has_perm("auth.create_sale_return"):
                            return JsonResponse({
                                "status": "error",
                                "message": gettext("You do not have permission to Create Sale Return")
                            })

                        json_data = json.dumps(data.get("serials"))
                        refund = data.get("walk_in_refund")
                        if refund is not None:
                            cash, bank = walk_in.amounts(refund)
                            with transaction.atomic(), connection.cursor() as cursor:
                                cursor.execute(
                                    "SELECT create_walk_in_sale_return(%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s)",
                                    [refund.get("sale_id"), data.get("party_name"), json_data,
                                     request.user.id, sale_return_date, walk_in.optional_text(data.get("description")),
                                     cash, bank, walk_in.optional_text(refund.get("reference")),
                                     refund.get("bank_sent") is True],
                                )
                                new_return_id = cursor.fetchone()[0]
                                save_document_attachments(request, "sale_return", new_return_id)
                            return JsonResponse({"success": True, "message": gettext("Sale Return Sucessfull"), "return_id": new_return_id})

                        with transaction.atomic(), connection.cursor() as cursor:
                            cursor.execute("SELECT create_sale_return(%s,%s,%s)",[data.get('party_name'),json_data,request.user.id])
                            new_return_id = cursor.fetchone()[0]
                            cursor.execute("SELECT set_return_date('sale',%s,%s)", [new_return_id, sale_return_date])
                            cursor.execute(
                                "UPDATE salesreturns SET description=%s WHERE sales_return_id=%s",
                                [(data.get("description") or "").strip() or None, new_return_id],
                            )
                            save_document_attachments(request, "sale_return", new_return_id)
                        return JsonResponse({"success": True, "message": gettext("Sale Return Sucessfull")})
                    except ValidationError as e:
                        return JsonResponse({"success": False, "message": e.messages[0] if hasattr(e, "messages") else str(e)})
                    except Exception as exc:
                        message = database_refusal(exc)
                        if walk_in.database_code(exc) == "WIP11":
                            return JsonResponse({"success": False, "message": message, "refresh_refund": True}, status=409)
                        if not message:
                            logger.exception("Could not post sale return")
                        return JsonResponse({"success": False, "message": message or gettext("Unable to Sale Return, Try Again!")})
                else:
                    # Executing update_sale_ return function
                    try:
                        if request.user.groups.filter(name="view_only_users").exists():
                            return JsonResponse({
                                "status": "error",
                                "message": gettext("You do not have permission to Update Sale Return")
                            })
                        
                        #  Access check for Update Sale Return Right
                        if not request.user.has_perm("auth.update_sale_return"):
                            return JsonResponse({
                                "status": "error",
                                "message": gettext("You do not have permission to Update Sale Return")
                            })

                        if _party_changed(sale_return_ID, data.get("party_name")):
                            return JsonResponse({"success": False, "message": gettext("The customer of a saved return cannot be changed.")})

                        if request.FILES and _sale_return_payload_matches_current(sale_return_ID, data, sale_return_date):
                            save_document_attachments(request, "sale_return", sale_return_ID)
                            return JsonResponse({"success": True, "message": gettext("Sale return attachments saved successfully.")})

                        json_data = json.dumps(data.get("serials"))
                        with transaction.atomic(), connection.cursor() as cursor:
                            cursor.execute("SELECT update_sale_return(%s,%s,%s)",[sale_return_ID,json_data,request.user.id])
                            cursor.execute("SELECT set_return_date('sale',%s,%s)", [sale_return_ID, sale_return_date])
                            cursor.execute(
                                "UPDATE salesreturns SET description=%s WHERE sales_return_id=%s",
                                [(data.get("description") or "").strip() or None, sale_return_ID],
                            )
                            save_document_attachments(request, "sale_return", sale_return_ID)
                        return JsonResponse({"success": True, "message": gettext("Sale-Return Updated Sucessfully")})
                    except ValidationError as e:
                        return JsonResponse({"success": False, "message": e.messages[0] if hasattr(e, "messages") else str(e)})
                    except Exception as e:
                        logger.exception('swallowed exception in %s', __name__)
                        return JsonResponse({"success": False, "message": database_refusal(e) or "Unable to Update Sale-Return, Try Again!"})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": f"Invalid Sale-Return Data!"})

        # Delete Sale Return
        if action == "delete":
            if not sale_return_ID:
                return JsonResponse({ "success": False, "message":gettext("Navigate to Return Invoice first") })
            
            try:
                if request.user.groups.filter(name="view_only_users").exists():
                    return JsonResponse({
                        "status": "error",
                        "message": gettext("You do not have permission to Delete Sale Return")
                    })
                
                 #  Access check for Delete Sale Return Right
                if not request.user.has_perm("auth.delete_sale_return"):
                    return JsonResponse({
                        "status": "error",
                        "message": gettext("You do not have permission to Delete Sale Return")
                    })

                with connection.cursor() as cursor:
                    cursor.execute("SELECT delete_sale_return(%s)",[sale_return_ID])
                    delete_document_attachments("sale_return", sale_return_ID)
                    return JsonResponse({"success": True, "message": gettext("Deleted Successfully")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": database_refusal(e) or "Unable to delete this Sale-Return! Try Again.."})


    return render(request,'sale_return_templates/sale_return_template.html')

@login_required
@kept_by_quantity
def sale_return_lookup(request,serial:str):
    if auto_serials_enabled(request):
        return JsonResponse({"success": False, "message": gettext("This company does not enter serial numbers.")})
    not_found = serial_not_found(request, serial)
    if not_found:
        return JsonResponse(not_found)
    #validating Serial Number
    try:
        serial = str(serial)
    except Exception as e:
        logger.exception('swallowed exception in %s', __name__)
        return JsonResponse({ "success": False, "message":gettext("Invalid Serial Number") })
    
    # checking in Current Stock
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT d.in_stock, d.is_reserved, d.reserved_for, d.reserved_draft_id, "
                "       d.current_status, d.sales_invoice_id, si.draft_invoice_id "
                "FROM get_serial_number_details(%s) d "
                "LEFT JOIN SalesInvoices si ON si.sales_invoice_id = d.sales_invoice_id",
                [serial])
            exists = cursor.fetchone()
            in_stock, is_reserved, reserved_for, reserved_draft_id = exists[0], exists[1], exists[2], exists[3]
            status, sales_invoice_id, from_draft_id = exists[4], exists[5], exists[6]
            if in_stock and is_reserved:
                return JsonResponse({
                    "success": False, "reserved": True,
                    "message": (gettext('Serial \'%(value0)s\' is reserved on draft invoice #%(value1)s for "%(value2)s", not sold, so there is nothing to return. Use Release Serials on the Draft Invoices screen instead.') % {'value0': f'{serial}', 'value1': f'{reserved_draft_id}', 'value2': f'{reserved_for}'}),
                })
            if in_stock:
                return JsonResponse({ "success": False, "message":gettext("The Serial '%(value0)s' already exists in stock!") % {'value0': f'{serial}'} })
            # Goods sold through a draft come back on their own document.
            if status == "Sold" and from_draft_id is not None:
                return JsonResponse({
                    "success": False, "from_draft": True,
                    "message": (gettext("Serial '%(value0)s' was sold on draft-based invoice #%(value1)s. Use the Confirmed Draft Return screen to return it.") % {'value0': f'{serial}', 'value1': f'{sales_invoice_id}'}),
                })

            cursor.execute("SELECT item_name,sold_price FROM get_serial_number_details(%s)",[serial])
            item = cursor.fetchall()
    except Exception as e:
        return JsonResponse({ "success": False, "message":gettext("The Serial '%(value0)s' is Invalid!") % {'value0': f'{serial}'} })

    return JsonResponse({ "success": True, "item_name": item[0][0], "item_price": item[0][1]})

@login_required  
@kept_by_quantity
def get_sale_return(request):
    from tenancy.capabilities import serial_inventory_view
    return serial_inventory_view(request, _serial_get_sale_return)


def _serial_get_sale_return(request):
    action = request.GET.get("action")
    current_id = request.GET.get("current_id")
    try:
        if action == "previous":
            
            if not current_id:
                
                # getting and  previous sale return ID
                try:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT get_last_sales_return_id()")
                        last_sale_return = cursor.fetchone()
                        
                        if not last_sale_return or not last_sale_return[0]:
                            return JsonResponse({"success": False, "message": gettext("No Last Sale-Return!")})
                        
                        try:
                            last_sale_return = last_sale_return[0]
    
                            current_id = int(last_sale_return) + 1
                        except Exception as e:
                            logger.exception('swallowed exception in %s', __name__)
                            return JsonResponse({"success": False, "message": gettext("Invalid Last Sale-Return data!")})
                except Exception as e:
                    logger.exception('swallowed exception in %s', __name__)
                    return JsonResponse({"success": False, "message": gettext("Data base Connection Error While getting Previous Sale-Return!")})
    
            # Validating Current sale-return ID
            try:
                current_id = int(current_id)
            except (ValueError, TypeError):
                return JsonResponse({"success": False, "message": gettext("Invalid Previous Sale-Return ID!")})
            
            # Fetching Previous Sale-return data from DB
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT get_previous_sales_return(%s)",[current_id])
                    result_data = cursor.fetchone()
                 
                if not result_data or not result_data[0]:
                    return JsonResponse({"success": False, "message": gettext("No Previous Sale-Return Found")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": gettext("Data base Connection Error While getting Previous Sale-Return!")})
        elif action == "next":
            # Validating Current sale-return ID
            try:
                current_id = int(current_id)
            except (ValueError, TypeError):
                return JsonResponse({"success": False, "message": gettext("No Next Sale-Return Found")})
            
            # Fetching Next sale-return data from DB
            try:

                with connection.cursor() as cursor:
                    cursor.execute("SELECT get_next_sales_return(%s)",[current_id])
                    result_data = cursor.fetchone()

                if not result_data or not result_data[0]:
                    return JsonResponse({"success": False, "message": gettext("No Next Sale-Return Found")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": gettext("Data base Connection Error While getting Next Sale-Return!")})
            
        elif action == "current": # If no action is provided means we have to fetch current sale-return ID
            
            # Validating Current sale-return ID
            try:
                current_id = int(current_id)
            except (ValueError, TypeError):
                return JsonResponse({"success": False, "message": gettext("No Sale-Return Found")})
            
            # Fetching Next sale-return data from DB
            try:

                with connection.cursor() as cursor:
                    cursor.execute("SELECT get_current_sales_return(%s)",[current_id])
                    result_data = cursor.fetchone()

                if not result_data or not result_data[0]:
                    return JsonResponse({"success": False, "message": gettext("No Sale-Return Found")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": gettext("Data base Connection Error While getting Next Sale-Return!")})
        else:
            pass
    except Exception as e:
        logger.exception('swallowed exception in %s', __name__)
        return JsonResponse({"success": False, "message": gettext("Data base Error!")})
    
    # Sending to frontend
    try:
        
        result = return_by_kind(request, return_without_serials(request, result_data[0], "sale"), "sale")
        return_id = result.get("sales_return_id")
        if return_id:
            result["walk_in_refunds"] = walk_in.refund_payments(return_id)
        return JsonResponse(result)
    except Exception:
        return JsonResponse({"success": False, "message": gettext("Invalid sale-return data format.")})
    

@login_required
def get_sale_return_summary(request):
    from tenancy.capabilities import serial_inventory_view
    return serial_inventory_view(request, _serial_get_sale_return_summary)


def _serial_get_sale_return_summary(request):
    try:
        from_date_str = request.GET.get("from")
        to_date_str = request.GET.get("to")

        # if user want sale summary in specific dates
        if from_date_str or to_date_str:
            # Validating Dates (must be in correct date format)
            try:
                # Adjust format according to your input (e.g. "YYYY-MM-DD")
                from_date = datetime.strptime(from_date_str, "%Y-%m-%d").date()
                to_date = datetime.strptime(to_date_str, "%Y-%m-%d").date()

                # Future Date Restriction
                if from_date > date.today() or to_date > date.today():
                    return JsonResponse({"success": False, "message": gettext("Dates can't be in Future")})

                # Making Date again Str
                from_date = from_date.strftime("%Y-%m-%d")
                to_date = to_date.strftime("%Y-%m-%d")

            except (ValueError, TypeError):
                return JsonResponse({"success": False, "message": gettext("Invalid date. Please enter a valid date in YYYY-MM-DD format.")})
            
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT get_sales_return_summary(%s, %s)",[from_date,to_date])
                    result = cursor.fetchone()
                
                if not result or not result[0]:
                    return JsonResponse({"success": False, "message": gettext("No Sale-Return Invoices found in the given date range!")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": gettext("Unable fetch Sale-Return Invoices, Check your Internet Connection!")})
        # if no date is specified then fetch last 20 sale invoice summary
        else:

            try:
                with connection.cursor() as cursor:
                    latest_documents(cursor, request, "get_sales_return_summary")
                    result = cursor.fetchone()

                if not result or not (result[0] or request.GET.get("skip")):
                    return JsonResponse({"success": False, "message": gettext("No Sale-Return Invoices found")})
            except Exception as e:
                
                return JsonResponse({"success": False, "message": gettext("Unable fetch Sale-Return Invoices, Check your Internet Connection!")})
        
        # now sending to frontend

        try:
            return JsonResponse(result[0], safe=False)
        except Exception as e:
            
            return JsonResponse({"success": False, "message": gettext("Unexpected Error Occured, Please Try again!")})
        

    except Exception:
        return JsonResponse({"success": False, "message": gettext("Invalid sale-return data format.")})
