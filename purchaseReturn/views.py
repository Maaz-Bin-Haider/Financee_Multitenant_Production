from django.utils.translation import gettext
# from django.shortcuts import render,redirect

import logging
logger = logging.getLogger(__name__)
# from django.db import connection
# from django.http import JsonResponse
# import json
# from django.contrib import messages
# from datetime import datetime, date
# from django.contrib.auth.decorators import login_required

# # Create your views here.

# @login_required
# def createPurchaseReturn(request):
#     if not request.user.has_perm("auth.view_purchase_return"):
#         messages.error(request, "You do not have permission to View Purchase Return")
#         return redirect("home:home")
     
#     if request.method == "POST":
#         try:
#             data = json.loads(request.body)
#             action = data.get("action")
#             purchase_return_ID = data.get("return_id")
#             if purchase_return_ID:
#                 purchase_return_ID = int(purchase_return_ID)
#         except json.JSONDecodeError:
#             return JsonResponse({"success": False, "message": "Invalid JSON"})
        
#         # New or Update Purchase Return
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
                
#                 # Validate purchase_return_date (must be in correct date format)
#                 try:
#                     # Adjust format according to your input (e.g. "YYYY-MM-DD")
#                     purchase_return_date = datetime.strptime(data.get("return_date"), "%Y-%m-%d").date()

#                     # Future Date Restriction
#                     if purchase_return_date > date.today():
#                         return JsonResponse({"success": False, "message": "Purchase Return date cannot be in the future."})

#                     # Making Date again Str
#                     purchase_return_date = purchase_return_date.strftime("%Y-%m-%d")

#                 except (ValueError, TypeError):
#                     return JsonResponse({"success": False, "message": "Invalid date. Please enter a valid date in YYYY-MM-DD format."})
                
#                 # Validate Serial Numbers
#                 try:
#                     for serial in data.get("serials"):
#                         # checking in Current Stock
#                         try:
#                             # Skipping when updating a purchase return invoice
#                             if purchase_return_ID:
#                                 with connection.cursor() as cursor:
#                                     cursor.execute("SELECT serial_exists_in_purchase_return(%s,%s)",[purchase_return_ID,serial])
#                                     exists = cursor.fetchone()

#                                     if exists:
#                                         continue

#                             with connection.cursor() as cursor:
#                                 cursor.execute("SELECT in_stock FROM get_serial_number_details(%s)",[serial])
#                                 exists = cursor.fetchone()
#                                 if not exists[0]:
#                                     return JsonResponse({ "success": False, "message":f"The Serial '{serial}' does not exists in stock!" })
                                
#                                 cursor.execute("SELECT vendor_name FROM get_serial_number_details(%s)",[serial])

#                                 # Validating provided party name for serial with actual party name  
#                                 vendor_name = cursor.fetchone()
#                                 if not vendor_name[0] == data.get("party_name"):
#                                     return JsonResponse({"success": False, "message": f"The serial number '{serial}' was purchased from {vendor_name}, not from {data.get('party_name')}."})
#                         except Exception as e:
#                             return JsonResponse({ "success": False, "message":f"The Serial '{serial}' does not exists in stock!" })
#                 except:
#                     return JsonResponse({"success": False, "message": "Invalid Serial Data!"}) 
                

#                 if not purchase_return_ID:
#                     # Executing Create_purchase_ return function
#                     try:
#                         if request.user.groups.filter(name="view_only_users").exists():
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Purchase Return"
#                             })
                        
#                         #  Access check for Create Purchase Return Right
#                         if not request.user.has_perm("auth.create_purchase_return"):
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Create Purchase Return"
#                             })
                        
#                         json_data = json.dumps(data.get("serials"))
#                         with connection.cursor() as cursor:
#                             # cursor.execute("SELECT create_purchase_return(%s,%s)",[data.get('party_name'),json_data])
#                             cursor.execute("SELECT create_purchase_return(%s,%s,%s)",[data.get('party_name'),json_data,request.user.id])
#                         return JsonResponse({"success": True, "message": "Purchase Return Sucessfull"}) 
#                     except Exception as e:
#                         return JsonResponse({"success": False, "message": f"Unable to Purchase Return, Try Again!"}) 
#                 else:
#                     # Executing update_purchase_ return function
#                     try:
#                         if request.user.groups.filter(name="view_only_users").exists():
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Update Purchase Return"
#                             })
                        
#                         #  Access check for Update Sale Right
#                         if not request.user.has_perm("auth.update_purchase_return"):
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Update Purchase Return"
#                             })
                        
#                         json_data = json.dumps(data.get("serials"))
#                         with connection.cursor() as cursor:
#                             cursor.execute("SELECT update_purchase_return(%s,%s)",[purchase_return_ID,json_data])
#                         return JsonResponse({"success": True, "message": "Purchase-Return Updated Sucessfully"}) 
#                     except Exception as e:
                        
#                         return JsonResponse({"success": False, "message": f"Unable to Update Purchase-Return, Try Again! {e}"})
#             except:
#                 pass

#         # Delete Purchase Return
#         if action == "delete":
#             if not purchase_return_ID:
#                 return JsonResponse({ "success": False, "message":"Navigate to Return Invoice first" })
            
#             try:
#                 if request.user.groups.filter(name="view_only_users").exists():
#                     return JsonResponse({
#                         "status": "error",
#                         "message": "You do not have permission to Delete Purchase Return"
#                     })
                
#                  #  Access check for Delete Purchase Return Right
#                 if not request.user.has_perm("auth.delete_purchase_return"):
#                     return JsonResponse({
#                         "status": "error",
#                         "message": "You do not have permission to Delete Purchase Return"
#                     })

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT delete_purchase_return(%s)",[purchase_return_ID])
#                     return JsonResponse({"success": True, "message": "Deleted Successfully"})
#             except Exception:
#                 return JsonResponse({"success": False, "message": "Unable to delete this Purchase-Return! Try Again.."})


#     return render(request,'purchase_return_templates/purchase_return_template.html')

# @login_required
# def purchase_return_lookup(request,serial:str):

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
#             if not exists[0]:
#                 return JsonResponse({ "success": False, "message":f"The Serial '{serial}' does not exists in stock!" })
            
#             cursor.execute("SELECT item_name,purchase_price FROM get_serial_number_details(%s)",[serial])
#             item = cursor.fetchall()
            
#     except Exception as e:
#         return JsonResponse({ "success": False, "message":f"The Serial '{serial}' does not exists in stock!" })
    
#     return JsonResponse({ "success": True, "item_name": item[0][0], "item_price": item[0][1]})
    
# @login_required
# def get_purchase_return(request):
#     action = request.GET.get("action")
#     current_id = request.GET.get("current_id")
#     try:
#         if action == "previous":
            
#             if not current_id:
                
#                 # getting and  previous purchase return ID
#                 try:
#                     with connection.cursor() as cursor:
#                         cursor.execute("SELECT get_last_purchase_return_id()")
#                         last_purchase_return = cursor.fetchone()
                        
#                         if not last_purchase_return or not last_purchase_return[0]:
#                             return JsonResponse({"success": False, "message": "No Last Purchase Return!"})
                        
#                         try:
#                             last_purchase_return = last_purchase_return[0]
    
#                             current_id = int(last_purchase_return) + 1
#                         except:
#                             return JsonResponse({"success": False, "message": "Invalid Last Purchase-Return data!"})
#                 except:
#                     return JsonResponse({"success": False, "message": "Data base Connection Error While getting Previous Purchase-Return!"})
    
#             # Validating Current purchase-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "Invalid Previous Purchase-Return ID!"})
            
#             # Fetching Previous purchase-return data from DB
#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_previous_purchase_return(%s)",[current_id])
#                     result_data = cursor.fetchone()
                 
#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Previous Purchase-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Previous Purchase-Return!"})
#         elif action == "next":
#             # Validating Current purchase-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "No Next Purchase-Return Found"})
            
#             # Fetching Next purchase-return data from DB
#             try:

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_next_purchase_return(%s)",[current_id])
#                     result_data = cursor.fetchone()

#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Next Purchase-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Next Purchase-Return!"})
            
#         elif action == "current": # If no action is provided means we have to fetch current purchase-return ID
            
#             # Validating Current purchase-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "No Purchase-Return Found"})
            
#             # Fetching Next purchase-return data from DB
#             try:

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_current_purchase_return(%s)",[current_id])
#                     result_data = cursor.fetchone()

#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Purchase-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Next Purchase-Return!"})
#         else:
#             pass
#     except:
#         return JsonResponse({"success": False, "message": "Data base Error!"})
    
#     # Sending to frontend
#     try:
        
#         return JsonResponse(result_data[0],safe=False)
#     except Exception:
#         return JsonResponse({"success": False, "message": "Invalid purchase-return data format."})
    

# @login_required
# def get_purchase_return_summary(request):
#     try:
#         from_date_str = request.GET.get("from")
#         to_date_str = request.GET.get("to")

#         # if user want purchasing summary in specific dates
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
#                     cursor.execute("SELECT get_purchase_return_summary(%s, %s)",[from_date,to_date])
#                     result = cursor.fetchone()
                
#                 if not result or not result[0]:
#                     return JsonResponse({"success": False, "message": "No Purchase-Return Invoices found in the given date range!"})
#             except:
#                 return JsonResponse({"success": False, "message": "Unable fetch Purchase-Return Invoices, Check your Internet Connection!"})
#         # if no date is specified then fetch last 20 purchase invoice summary
#         else:
            
#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_purchase_return_summary()")
#                     result = cursor.fetchone()
                
#                 if not result or not result[0]:
#                     return JsonResponse({"success": False, "message": "No Purchase-Return Invoices found"})
#             except Exception as e:
                
#                 return JsonResponse({"success": False, "message": "Unable fetch Purchase-Return Invoices, Check your Internet Connection!"})
        
#         # now sending to frontend

#         try:
#             return JsonResponse(result[0], safe=False)
#         except Exception as e:
            
#             return JsonResponse({"success": False, "message": "Unexpected Error Occured, Please Try again!"})
        

#     except Exception:
#         return JsonResponse({"success": False, "message": "Invalid purchase-return data format."})


# from django.shortcuts import render,redirect
# from django.db import connection
# from django.http import JsonResponse
# import json
# from django.contrib import messages
# from datetime import datetime, date
# from django.contrib.auth.decorators import login_required

# # Create your views here.

# @login_required
# def createPurchaseReturn(request):
#     if not request.user.has_perm("auth.view_purchase_return"):
#         messages.error(request, "You do not have permission to View Purchase Return")
#         return redirect("home:home")
     
#     if request.method == "POST":
#         try:
#             data = json.loads(request.body)
#             action = data.get("action")
#             purchase_return_ID = data.get("return_id")
#             if purchase_return_ID:
#                 purchase_return_ID = int(purchase_return_ID)
#         except json.JSONDecodeError:
#             return JsonResponse({"success": False, "message": "Invalid JSON"})
        
#         # New or Update Purchase Return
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
                
#                 # Validate purchase_return_date (must be in correct date format)
#                 try:
#                     # Adjust format according to your input (e.g. "YYYY-MM-DD")
#                     purchase_return_date = datetime.strptime(data.get("return_date"), "%Y-%m-%d").date()

#                     # Future Date Restriction
#                     if purchase_return_date > date.today():
#                         return JsonResponse({"success": False, "message": "Purchase Return date cannot be in the future."})

#                     # Making Date again Str
#                     purchase_return_date = purchase_return_date.strftime("%Y-%m-%d")

#                 except (ValueError, TypeError):
#                     return JsonResponse({"success": False, "message": "Invalid date. Please enter a valid date in YYYY-MM-DD format."})
                
#                 # Validate Serial Numbers
#                 try:
#                     for serial in data.get("serials"):
#                         # checking in Current Stock
#                         try:
#                             # Skipping when updating a purchase return invoice
#                             if purchase_return_ID:
#                                 with connection.cursor() as cursor:
#                                     cursor.execute("SELECT serial_exists_in_purchase_return(%s,%s)",[purchase_return_ID,serial])
#                                     exists = cursor.fetchone()

#                                     if exists:
#                                         continue

#                             with connection.cursor() as cursor:
#                                 cursor.execute("SELECT in_stock FROM get_serial_number_details(%s)",[serial])
#                                 exists = cursor.fetchone()
#                                 if not exists[0]:
#                                     return JsonResponse({ "success": False, "message":f"The Serial '{serial}' does not exists in stock!" })
                                
#                                 cursor.execute("SELECT vendor_name FROM get_serial_number_details(%s)",[serial])

#                                 # Validating provided party name for serial with actual party name  
#                                 vendor_name = cursor.fetchone()
#                                 if not vendor_name[0] == data.get("party_name"):
#                                     return JsonResponse({"success": False, "message": f"The serial number '{serial}' was purchased from {vendor_name}, not from {data.get('party_name')}."})
#                         except Exception as e:
#                             return JsonResponse({ "success": False, "message":f"The Serial '{serial}' does not exists in stock!" })
#                 except:
#                     return JsonResponse({"success": False, "message": "Invalid Serial Data!"}) 
                

#                 if not purchase_return_ID:
#                     # Executing Create_purchase_ return function
#                     try:
#                         if request.user.groups.filter(name="view_only_users").exists():
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Purchase Return"
#                             })
                        
#                         #  Access check for Create Purchase Return Right
#                         if not request.user.has_perm("auth.create_purchase_return"):
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Create Purchase Return"
#                             })
                        
#                         json_data = json.dumps(data.get("serials"))
#                         with connection.cursor() as cursor:
#                             cursor.execute("SELECT create_purchase_return(%s,%s,%s)",[data.get('party_name'),json_data,request.user.id])
#                         return JsonResponse({"success": True, "message": "Purchase Return Sucessfull"}) 
#                     except Exception as e:
#                         return JsonResponse({"success": False, "message": f"Unable to Purchase Return, Try Again!"}) 
#                 else:
#                     # Executing update_purchase_ return function
#                     try:
#                         if request.user.groups.filter(name="view_only_users").exists():
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Update Purchase Return"
#                             })
                        
#                         #  Access check for Update Sale Right
#                         if not request.user.has_perm("auth.update_purchase_return"):
#                             return JsonResponse({
#                                 "status": "error",
#                                 "message": "You do not have permission to Update Purchase Return"
#                             })
                        
#                         json_data = json.dumps(data.get("serials"))
#                         with connection.cursor() as cursor:
#                             cursor.execute("SELECT update_purchase_return(%s,%s)",[purchase_return_ID,json_data])
#                         return JsonResponse({"success": True, "message": "Purchase-Return Updated Sucessfully"}) 
#                     except Exception as e:
                        
#                         return JsonResponse({"success": False, "message": f"Unable to Update Purchase-Return, Try Again! {e}"})
#             except:
#                 pass

#         # Delete Purchase Return
#         if action == "delete":
#             if not purchase_return_ID:
#                 return JsonResponse({ "success": False, "message":"Navigate to Return Invoice first" })
            
#             try:
#                 if request.user.groups.filter(name="view_only_users").exists():
#                     return JsonResponse({
#                         "status": "error",
#                         "message": "You do not have permission to Delete Purchase Return"
#                     })
                
#                  #  Access check for Delete Purchase Return Right
#                 if not request.user.has_perm("auth.delete_purchase_return"):
#                     return JsonResponse({
#                         "status": "error",
#                         "message": "You do not have permission to Delete Purchase Return"
#                     })

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT delete_purchase_return(%s)",[purchase_return_ID])
#                     return JsonResponse({"success": True, "message": "Deleted Successfully"})
#             except Exception:
#                 return JsonResponse({"success": False, "message": "Unable to delete this Purchase-Return! Try Again.."})


#     return render(request,'purchase_return_templates/purchase_return_template.html')

# @login_required
# def purchase_return_lookup(request,serial:str):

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
#             if not exists[0]:
#                 return JsonResponse({ "success": False, "message":f"The Serial '{serial}' does not exists in stock!" })
            
#             cursor.execute("SELECT item_name,purchase_price FROM get_serial_number_details(%s)",[serial])
#             item = cursor.fetchall()
            
#     except Exception as e:
#         return JsonResponse({ "success": False, "message":f"The Serial '{serial}' does not exists in stock!" })
    
#     return JsonResponse({ "success": True, "item_name": item[0][0], "item_price": item[0][1]})
    
# @login_required
# def get_purchase_return(request):
#     action = request.GET.get("action")
#     current_id = request.GET.get("current_id")
#     try:
#         if action == "previous":
            
#             if not current_id:
                
#                 # getting and  previous purchase return ID
#                 try:
#                     with connection.cursor() as cursor:
#                         cursor.execute("SELECT get_last_purchase_return_id()")
#                         last_purchase_return = cursor.fetchone()
                        
#                         if not last_purchase_return or not last_purchase_return[0]:
#                             return JsonResponse({"success": False, "message": "No Last Purchase Return!"})
                        
#                         try:
#                             last_purchase_return = last_purchase_return[0]
    
#                             current_id = int(last_purchase_return) + 1
#                         except:
#                             return JsonResponse({"success": False, "message": "Invalid Last Purchase-Return data!"})
#                 except:
#                     return JsonResponse({"success": False, "message": "Data base Connection Error While getting Previous Purchase-Return!"})
    
#             # Validating Current purchase-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "Invalid Previous Purchase-Return ID!"})
            
#             # Fetching Previous purchase-return data from DB
#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_previous_purchase_return(%s)",[current_id])
#                     result_data = cursor.fetchone()
                 
#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Previous Purchase-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Previous Purchase-Return!"})
#         elif action == "next":
#             # Validating Current purchase-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "No Next Purchase-Return Found"})
            
#             # Fetching Next purchase-return data from DB
#             try:

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_next_purchase_return(%s)",[current_id])
#                     result_data = cursor.fetchone()

#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Next Purchase-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Next Purchase-Return!"})
            
#         elif action == "current": # If no action is provided means we have to fetch current purchase-return ID
            
#             # Validating Current purchase-return ID
#             try:
#                 current_id = int(current_id)
#             except (ValueError, TypeError):
#                 return JsonResponse({"success": False, "message": "No Purchase-Return Found"})
            
#             # Fetching Next purchase-return data from DB
#             try:

#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_current_purchase_return(%s)",[current_id])
#                     result_data = cursor.fetchone()

#                 if not result_data or not result_data[0]:
#                     return JsonResponse({"success": False, "message": "No Purchase-Return Found"})
#             except:
#                 return JsonResponse({"success": False, "message": "Data base Connection Error While getting Next Purchase-Return!"})
#         else:
#             pass
#     except:
#         return JsonResponse({"success": False, "message": "Data base Error!"})
    
#     # Sending to frontend
#     try:
        
#         return JsonResponse(result_data[0],safe=False)
#     except Exception:
#         return JsonResponse({"success": False, "message": "Invalid purchase-return data format."})
    

# @login_required
# def get_purchase_return_summary(request):
#     try:
#         from_date_str = request.GET.get("from")
#         to_date_str = request.GET.get("to")

#         # if user want purchasing summary in specific dates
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
#                     cursor.execute("SELECT get_purchase_return_summary(%s, %s)",[from_date,to_date])
#                     result = cursor.fetchone()
                
#                 if not result or not result[0]:
#                     return JsonResponse({"success": False, "message": "No Purchase-Return Invoices found in the given date range!"})
#             except:
#                 return JsonResponse({"success": False, "message": "Unable fetch Purchase-Return Invoices, Check your Internet Connection!"})
#         # if no date is specified then fetch last 20 purchase invoice summary
#         else:
            
#             try:
#                 with connection.cursor() as cursor:
#                     cursor.execute("SELECT get_purchase_return_summary()")
#                     result = cursor.fetchone()
                
#                 if not result or not result[0]:
#                     return JsonResponse({"success": False, "message": "No Purchase-Return Invoices found"})
#             except Exception as e:
                
#                 return JsonResponse({"success": False, "message": "Unable fetch Purchase-Return Invoices, Check your Internet Connection!"})
        
#         # now sending to frontend

#         try:
#             return JsonResponse(result[0], safe=False)
#         except Exception as e:
            
#             return JsonResponse({"success": False, "message": "Unexpected Error Occured, Please Try again!"})
        

#     except Exception:
#         return JsonResponse({"success": False, "message": "Invalid purchase-return data format."})


from django.shortcuts import render,redirect
from django.db import connection, transaction
from django.http import JsonResponse
import json
from django.contrib import messages
from datetime import datetime, date
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from attachments.utils import (
    delete_document_attachments,
    parse_json_or_multipart_payload,
    save_document_attachments,
    validate_request_attachments,
)
from financee.entry_dates import too_early
from financee.history import latest_documents
from financee.save_once import save_once
from auto_serials.returns import return_post, return_without_serials
from auto_serials.state import auto_serials_enabled, database_refusal
from auto_serial_items.documents import kept_by_quantity, serial_not_found
from auto_serial_items.returns import check_return, fill_return, return_by_kind

# Create your views here.


def _return_serials(serials):
    return sorted(str(serial or "").strip().upper() for serial in serials or [])


def _party_changed(return_id, name):
    """A saved return keeps its party: its pieces and its money stand on that party's account."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT p.party_name FROM purchasereturns r JOIN parties p ON p.party_id = r.vendor_id "
                       "WHERE r.purchase_return_id = %s", [return_id])
        saved = cursor.fetchone()
    return bool(saved) and saved[0].strip().upper() != (name or "").strip().upper()


def _purchase_return_payload_matches_current(return_id, data, return_date):
    with connection.cursor() as cursor:
        cursor.execute("SELECT get_current_purchase_return(%s)", [return_id])
        current = cursor.fetchone()[0]

    if isinstance(current, str):
        current = json.loads(current)
    if not current:
        return False

    current_serials = [item.get("serial_number") for item in current.get("items") or []]
    return (
        (current.get("Vendor") or "").strip().upper() == (data.get("party_name") or "").strip().upper()
        and str(current.get("return_date") or "") == str(return_date)
        and (current.get("description") or "").strip() == (data.get("description") or "").strip()
        and _return_serials(current_serials) == _return_serials(data.get("serials"))
    )


@login_required
@save_once
@kept_by_quantity
def createPurchaseReturn(request):
    from tenancy.capabilities import serial_inventory_view
    return serial_inventory_view(request, _serial_create_purchase_return)


def _serial_create_purchase_return(request):
    if not request.user.has_perm("auth.view_purchase_return"):
        messages.error(request, gettext("You do not have permission to View Purchase Return"))
        return redirect("home:home")
     
    if request.method == "POST":
        try:
            data = parse_json_or_multipart_payload(request)
            action = data.get("action")
            purchase_return_ID = data.get("return_id")
            if purchase_return_ID:
                purchase_return_ID = int(purchase_return_ID)
        except json.JSONDecodeError:
            return JsonResponse({"success": False, "message": gettext("Invalid JSON")})

        # A company with automatic serials returns by bill, item and quantity.
        if auto_serials_enabled(request):
            return return_post(request, data, action, purchase_return_ID, "purchase")
        # A company that keeps some items by quantity: the lines by quantity are read here.
        answer = check_return(request, data, action, purchase_return_ID, "purchase")
        if answer:
            return answer
        
        # New or Update Purchase Return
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
                
                # Validate purchase_return_date (must be in correct date format)
                try:
                    # Adjust format according to your input (e.g. "YYYY-MM-DD")
                    purchase_return_date = datetime.strptime(data.get("return_date"), "%Y-%m-%d").date()

                    # Future Date Restriction
                    if purchase_return_date > date.today():
                        return JsonResponse({"success": False, "message": gettext("Purchase Return date cannot be in the future.")})
                    if too_early(purchase_return_date):
                        return JsonResponse({"success": False, "message": too_early(purchase_return_date)})

                    # Making Date again Str
                    purchase_return_date = purchase_return_date.strftime("%Y-%m-%d")

                except (ValueError, TypeError):
                    return JsonResponse({"success": False, "message": gettext("Invalid date. Please enter a valid date in YYYY-MM-DD format.")})
                
                # Validate Serial Numbers
                try:
                    for serial in data.get("serials"):
                        # checking in Current Stock
                        try:
                            # Skipping when updating a purchase return invoice
                            if purchase_return_ID:
                                with connection.cursor() as cursor:
                                    cursor.execute("SELECT serial_exists_in_purchase_return(%s,%s)",[purchase_return_ID,serial])
                                    exists = cursor.fetchone()

                                    if exists:
                                        continue

                            with connection.cursor() as cursor:
                                cursor.execute("SELECT in_stock FROM get_serial_number_details(%s)",[serial])
                                exists = cursor.fetchone()
                                if not exists[0]:
                                    return JsonResponse({ "success": False, "message":gettext("The Serial '%(value0)s' does not exists in stock!") % {'value0': f'{serial}'} })
                                
                                cursor.execute("SELECT vendor_name FROM get_serial_number_details(%s)",[serial])

                                # Validating provided party name for serial with actual party name  
                                vendor_name = cursor.fetchone()
                                if not (vendor_name and vendor_name[0] == data.get("party_name")):
                                    _bought_from = vendor_name[0] if vendor_name else "no one"
                                    return JsonResponse({"success": False, "message": gettext("The serial number '%(value0)s' was purchased from %(value1)s, not from %(value2)s.") % {'value0': f'{serial}', 'value1': f'{_bought_from}', 'value2': f"{data.get('party_name')}"}})
                        except Exception as e:
                            return JsonResponse({ "success": False, "message":gettext("The Serial '%(value0)s' does not exists in stock!") % {'value0': f'{serial}'} })
                except Exception as e:
                    logger.exception('swallowed exception in %s', __name__)
                    return JsonResponse({"success": False, "message": gettext("Invalid Serial Data!")})
                
                # The pieces the lines by quantity mean, after the typed serials.
                refusal = fill_return(request, data, purchase_return_ID, "purchase")
                if refusal:
                    return refusal

                if not purchase_return_ID:
                    # Executing Create_purchase_ return function
                    try:
                        if request.user.groups.filter(name="view_only_users").exists():
                            return JsonResponse({
                                "status": "error",
                                "message": gettext("You do not have permission to Purchase Return")
                            })
                        
                        #  Access check for Create Purchase Return Right
                        if not request.user.has_perm("auth.create_purchase_return"):
                            return JsonResponse({
                                "status": "error",
                                "message": gettext("You do not have permission to Create Purchase Return")
                            })
                        
                        json_data = json.dumps(data.get("serials"))
                        with transaction.atomic(), connection.cursor() as cursor:
                            cursor.execute("SELECT create_purchase_return(%s,%s,%s)",[data.get('party_name'),json_data,request.user.id])
                            new_return_id = cursor.fetchone()[0]
                            cursor.execute("SELECT set_return_date('purchase',%s,%s)", [new_return_id, purchase_return_date])
                            cursor.execute(
                                "UPDATE purchasereturns SET description=%s WHERE purchase_return_id=%s",
                                [(data.get("description") or "").strip() or None, new_return_id],
                            )
                            save_document_attachments(request, "purchase_return", new_return_id)
                        return JsonResponse({"success": True, "message": gettext("Purchase Return Sucessfull")})
                    except ValidationError as e:
                        return JsonResponse({"success": False, "message": e.messages[0] if hasattr(e, "messages") else str(e)})
                    except Exception as e:
                        logger.exception('swallowed exception in %s', __name__)
                        return JsonResponse({"success": False, "message": database_refusal(e) or f"Unable to Purchase Return, Try Again!"}) 
                else:
                    # Executing update_purchase_ return function
                    try:
                        if request.user.groups.filter(name="view_only_users").exists():
                            return JsonResponse({
                                "status": "error",
                                "message": gettext("You do not have permission to Update Purchase Return")
                            })
                        
                        #  Access check for Update Sale Right
                        if not request.user.has_perm("auth.update_purchase_return"):
                            return JsonResponse({
                                "status": "error",
                                "message": gettext("You do not have permission to Update Purchase Return")
                            })

                        if _party_changed(purchase_return_ID, data.get("party_name")):
                            return JsonResponse({"success": False, "message": gettext("The vendor of a saved return cannot be changed.")})

                        if request.FILES and _purchase_return_payload_matches_current(purchase_return_ID, data, purchase_return_date):
                            save_document_attachments(request, "purchase_return", purchase_return_ID)
                            return JsonResponse({"success": True, "message": gettext("Purchase return attachments saved successfully.")})
                        
                        json_data = json.dumps(data.get("serials"))
                        with transaction.atomic(), connection.cursor() as cursor:
                            cursor.execute("SELECT update_purchase_return(%s,%s,%s)",[purchase_return_ID,json_data,request.user.id])
                            cursor.execute("SELECT set_return_date('purchase',%s,%s)", [purchase_return_ID, purchase_return_date])
                            cursor.execute(
                                "UPDATE purchasereturns SET description=%s WHERE purchase_return_id=%s",
                                [(data.get("description") or "").strip() or None, purchase_return_ID],
                            )
                            save_document_attachments(request, "purchase_return", purchase_return_ID)
                        return JsonResponse({"success": True, "message": gettext("Purchase-Return Updated Sucessfully")})
                    except ValidationError as e:
                        return JsonResponse({"success": False, "message": e.messages[0] if hasattr(e, "messages") else str(e)})
                    except Exception as e:
                        logger.exception('swallowed exception in %s', __name__)
                        return JsonResponse({"success": False, "message": database_refusal(e) or "Unable to Update Purchase-Return, Try Again!"})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": "Invalid Purchase-Return Data!"})

        # Delete Purchase Return
        if action == "delete":
            if not purchase_return_ID:
                return JsonResponse({ "success": False, "message":gettext("Navigate to Return Invoice first") })
            
            try:
                if request.user.groups.filter(name="view_only_users").exists():
                    return JsonResponse({
                        "status": "error",
                        "message": gettext("You do not have permission to Delete Purchase Return")
                    })
                
                 #  Access check for Delete Purchase Return Right
                if not request.user.has_perm("auth.delete_purchase_return"):
                    return JsonResponse({
                        "status": "error",
                        "message": gettext("You do not have permission to Delete Purchase Return")
                    })

                with connection.cursor() as cursor:
                    cursor.execute("SELECT delete_purchase_return(%s)",[purchase_return_ID])
                    delete_document_attachments("purchase_return", purchase_return_ID)
                    return JsonResponse({"success": True, "message": gettext("Deleted Successfully")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": database_refusal(e) or "Unable to delete this Purchase-Return! Try Again.."})


    return render(request,'purchase_return_templates/purchase_return_template.html')

@login_required
@kept_by_quantity
def purchase_return_lookup(request,serial:str):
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
                "SELECT in_stock, is_reserved, reserved_for, reserved_draft_id "
                "FROM get_serial_number_details(%s)", [serial])
            exists = cursor.fetchone()
            if not exists[0]:
                return JsonResponse({ "success": False, "message":gettext("The Serial '%(value0)s' does not exists in stock!") % {'value0': f'{serial}'} })
            # A unit held for a customer on a draft cannot go back to the vendor.
            if exists[1]:
                return JsonResponse({
                    "success": False, "reserved": True,
                    "message": (gettext('Serial \'%(value0)s\' is reserved for "%(value1)s" on draft invoice #%(value2)s. Release it from that draft first, or convert that draft instead.') % {'value0': f'{serial}', 'value1': f'{exists[2]}', 'value2': f'{exists[3]}'}),
                })

            cursor.execute("SELECT item_name,purchase_price FROM get_serial_number_details(%s)",[serial])
            item = cursor.fetchall()
            
    except Exception as e:
        return JsonResponse({ "success": False, "message":gettext("The Serial '%(value0)s' does not exists in stock!") % {'value0': f'{serial}'} })
    
    return JsonResponse({ "success": True, "item_name": item[0][0], "item_price": item[0][1]})
    
@login_required
@kept_by_quantity
def get_purchase_return(request):
    from tenancy.capabilities import serial_inventory_view
    return serial_inventory_view(request, _serial_get_purchase_return)


def _serial_get_purchase_return(request):
    action = request.GET.get("action")
    current_id = request.GET.get("current_id")
    try:
        if action == "previous":
            
            if not current_id:
                
                # getting and  previous purchase return ID
                try:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT get_last_purchase_return_id()")
                        last_purchase_return = cursor.fetchone()
                        
                        if not last_purchase_return or not last_purchase_return[0]:
                            return JsonResponse({"success": False, "message": gettext("No Last Purchase Return!")})
                        
                        try:
                            last_purchase_return = last_purchase_return[0]
    
                            current_id = int(last_purchase_return) + 1
                        except Exception as e:
                            logger.exception('swallowed exception in %s', __name__)
                            return JsonResponse({"success": False, "message": gettext("Invalid Last Purchase-Return data!")})
                except Exception as e:
                    logger.exception('swallowed exception in %s', __name__)
                    return JsonResponse({"success": False, "message": gettext("Data base Connection Error While getting Previous Purchase-Return!")})
    
            # Validating Current purchase-return ID
            try:
                current_id = int(current_id)
            except (ValueError, TypeError):
                return JsonResponse({"success": False, "message": gettext("Invalid Previous Purchase-Return ID!")})
            
            # Fetching Previous purchase-return data from DB
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT get_previous_purchase_return(%s)",[current_id])
                    result_data = cursor.fetchone()
                 
                if not result_data or not result_data[0]:
                    return JsonResponse({"success": False, "message": gettext("No Previous Purchase-Return Found")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": gettext("Data base Connection Error While getting Previous Purchase-Return!")})
        elif action == "next":
            # Validating Current purchase-return ID
            try:
                current_id = int(current_id)
            except (ValueError, TypeError):
                return JsonResponse({"success": False, "message": gettext("No Next Purchase-Return Found")})
            
            # Fetching Next purchase-return data from DB
            try:

                with connection.cursor() as cursor:
                    cursor.execute("SELECT get_next_purchase_return(%s)",[current_id])
                    result_data = cursor.fetchone()

                if not result_data or not result_data[0]:
                    return JsonResponse({"success": False, "message": gettext("No Next Purchase-Return Found")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": gettext("Data base Connection Error While getting Next Purchase-Return!")})
            
        elif action == "current": # If no action is provided means we have to fetch current purchase-return ID
            
            # Validating Current purchase-return ID
            try:
                current_id = int(current_id)
            except (ValueError, TypeError):
                return JsonResponse({"success": False, "message": gettext("No Purchase-Return Found")})
            
            # Fetching Next purchase-return data from DB
            try:

                with connection.cursor() as cursor:
                    cursor.execute("SELECT get_current_purchase_return(%s)",[current_id])
                    result_data = cursor.fetchone()

                if not result_data or not result_data[0]:
                    return JsonResponse({"success": False, "message": gettext("No Purchase-Return Found")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": gettext("Data base Connection Error While getting Next Purchase-Return!")})
        else:
            pass
    except Exception as e:
        logger.exception('swallowed exception in %s', __name__)
        return JsonResponse({"success": False, "message": gettext("Data base Error!")})
    
    # Sending to frontend
    try:
        
        return JsonResponse(return_by_kind(request, return_without_serials(request, result_data[0], "purchase"),
                                           "purchase"), safe=False)
    except Exception:
        return JsonResponse({"success": False, "message": gettext("Invalid purchase-return data format.")})
    

@login_required
def get_purchase_return_summary(request):
    from tenancy.capabilities import serial_inventory_view
    return serial_inventory_view(request, _serial_get_purchase_return_summary)


def _serial_get_purchase_return_summary(request):
    try:
        from_date_str = request.GET.get("from")
        to_date_str = request.GET.get("to")

        # if user want purchasing summary in specific dates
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
                    cursor.execute("SELECT get_purchase_return_summary(%s, %s)",[from_date,to_date])
                    result = cursor.fetchone()
                
                if not result or not result[0]:
                    return JsonResponse({"success": False, "message": gettext("No Purchase-Return Invoices found in the given date range!")})
            except Exception as e:
                logger.exception('swallowed exception in %s', __name__)
                return JsonResponse({"success": False, "message": gettext("Unable fetch Purchase-Return Invoices, Check your Internet Connection!")})
        # if no date is specified then fetch last 20 purchase invoice summary
        else:
            
            try:
                with connection.cursor() as cursor:
                    latest_documents(cursor, request, "get_purchase_return_summary")
                    result = cursor.fetchone()
                
                if not result or not (result[0] or request.GET.get("skip")):
                    return JsonResponse({"success": False, "message": gettext("No Purchase-Return Invoices found")})
            except Exception as e:
                
                return JsonResponse({"success": False, "message": gettext("Unable fetch Purchase-Return Invoices, Check your Internet Connection!")})
        
        # now sending to frontend

        try:
            return JsonResponse(result[0], safe=False)
        except Exception as e:
            
            return JsonResponse({"success": False, "message": gettext("Unexpected Error Occured, Please Try again!")})
        

    except Exception:
        return JsonResponse({"success": False, "message": gettext("Invalid purchase-return data format.")})
