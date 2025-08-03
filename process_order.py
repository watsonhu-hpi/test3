def process_customer_order(order_data, inventory, user_profile, payment_info, shipping_options, discount_codes, promotion_rules, marketplace_settings, event_log, notification_service):
    """
    Process a customer order with complex business logic and multiple decision points.
    This function has high cyclomatic complexity for code analysis tool testing.
    """
    # Initialize variables
    order_status = "pending"
    total_price = 0.0
    applied_discounts = []
    shipping_cost = 0.0
    tax_amount = 0.0
    notification_queue = []
    
    # Validate order basics
    if not order_data or not isinstance(order_data, dict):
        event_log.error("Invalid order data format")
        return {"status": "failed", "reason": "invalid_data"}
    
    if "items" not in order_data or not order_data["items"]:
        event_log.warning("Order contains no items")
        return {"status": "failed", "reason": "no_items"}
    
    # Process each item in the order
    for item in order_data["items"]:
        # Check inventory availability
        if item["product_id"] not in inventory:
            event_log.warning(f"Product {item['product_id']} not found in inventory")
            if marketplace_settings.get("allow_backorders", False):
                notification_queue.append({
                    "type": "backorder",
                    "item_id": item["product_id"],
                    "quantity": item["quantity"]
                })
            else:
                return {"status": "failed", "reason": "item_unavailable", "product_id": item["product_id"]}
        
        # Check quantity availability
        available_quantity = inventory.get(item["product_id"], {}).get("quantity", 0)
        if available_quantity < item["quantity"]:
            if marketplace_settings.get("allow_partial_orders", False):
                item["quantity"] = available_quantity
                notification_queue.append({
                    "type": "partial_fulfillment",
                    "item_id": item["product_id"],
                    "requested": item["quantity"],
                    "available": available_quantity
                })
            elif marketplace_settings.get("allow_backorders", False):
                notification_queue.append({
                    "type": "backorder",
                    "item_id": item["product_id"],
                    "quantity": item["quantity"] - available_quantity
                })
            else:
                return {"status": "failed", "reason": "insufficient_quantity", "product_id": item["product_id"]}
        
        # Calculate item price including any item-specific discounts
        item_price = inventory[item["product_id"]]["price"] * item["quantity"]
        
        # Apply product-specific discounts if applicable
        if "product_discounts" in item and marketplace_settings.get("allow_product_discounts", True):
            for discount in item["product_discounts"]:
                if discount["type"] == "percentage" and discount["value"] <= marketplace_settings.get("max_percentage_discount", 50):
                    discount_amount = item_price * (discount["value"] / 100)
                    item_price -= discount_amount
                    applied_discounts.append({
                        "name": discount["name"],
                        "amount": discount_amount,
                        "product_id": item["product_id"]
                    })
                elif discount["type"] == "fixed" and discount["value"] <= item_price:
                    item_price -= discount["value"]
                    applied_discounts.append({
                        "name": discount["name"],
                        "amount": discount["value"],
                        "product_id": item["product_id"]
                    })
        
        # Update total price
        total_price += item_price
    
    # Check user membership tier for additional discounts
    if "membership_tier" in user_profile:
        tier = user_profile["membership_tier"]
        if tier == "gold" and marketplace_settings.get("gold_member_discount", 0) > 0:
            discount_percent = marketplace_settings["gold_member_discount"]
            discount_amount = total_price * (discount_percent / 100)
            total_price -= discount_amount
            applied_discounts.append({
                "name": "Gold Member Discount",
                "amount": discount_amount
            })
        elif tier == "silver" and marketplace_settings.get("silver_member_discount", 0) > 0:
            discount_percent = marketplace_settings["silver_member_discount"]
            discount_amount = total_price * (discount_percent / 100)
            total_price -= discount_amount
            applied_discounts.append({
                "name": "Silver Member Discount",
                "amount": discount_amount
            })
        elif tier == "bronze" and total_price >= marketplace_settings.get("bronze_discount_threshold", 100):
            discount_percent = marketplace_settings.get("bronze_member_discount", 0)
            discount_amount = total_price * (discount_percent / 100)
            total_price -= discount_amount
            applied_discounts.append({
                "name": "Bronze Member Discount",
                "amount": discount_amount
            })
    
    # Apply general discount codes
    if "discount_codes" in order_data and discount_codes:
        for code in order_data["discount_codes"]:
            if code in discount_codes:
                discount_info = discount_codes[code]
                
                # Check if discount is still valid
                if "expiry_date" in discount_info and discount_info["expiry_date"] < order_data.get("order_date"):
                    continue
                
                # Check if minimum order value requirement is met
                if "min_order_value" in discount_info and total_price < discount_info["min_order_value"]:
                    continue
                
                # Apply discount based on type
                if discount_info["type"] == "percentage":
                    discount_amount = total_price * (discount_info["value"] / 100)
                    if "max_discount" in discount_info and discount_amount > discount_info["max_discount"]:
                        discount_amount = discount_info["max_discount"]
                    total_price -= discount_amount
                    applied_discounts.append({
                        "name": discount_info.get("name", code),
                        "amount": discount_amount,
                        "code": code
                    })
                elif discount_info["type"] == "fixed":
                    discount_amount = discount_info["value"]
                    total_price -= discount_amount
                    applied_discounts.append({
                        "name": discount_info.get("name", code),
                        "amount": discount_amount,
                        "code": code
                    })
    
    # Check for promotional rules
    if promotion_rules:
        for rule in promotion_rules:
            # Skip inactive promotions
            if not rule.get("active", True):
                continue
                
            rule_applies = True
            
            # Check if order meets all conditions for the promotion
            if "min_items" in rule and len(order_data["items"]) < rule["min_items"]:
                rule_applies = False
                
            if "min_order_value" in rule and total_price < rule["min_order_value"]:
                rule_applies = False
                
            if "required_products" in rule:
                has_required_products = False
                for item in order_data["items"]:
                    if item["product_id"] in rule["required_products"]:
                        has_required_products = True
                        break
                if not has_required_products:
                    rule_applies = False
            
            # Apply promotion if all conditions are met
            if rule_applies:
                if rule["type"] == "free_shipping":
                    shipping_cost = 0
                    applied_discounts.append({
                        "name": rule.get("name", "Free Shipping Promotion"),
                        "type": "free_shipping"
                    })
                elif rule["type"] == "percentage_discount":
                    discount_amount = total_price * (rule["value"] / 100)
                    total_price -= discount_amount
                    applied_discounts.append({
                        "name": rule.get("name", "Promotional Discount"),
                        "amount": discount_amount
                    })
                elif rule["type"] == "gift":
                    notification_queue.append({
                        "type": "add_gift",
                        "gift_id": rule["gift_id"]
                    })
    
    # Calculate shipping cost if not already set to free
    if shipping_cost == 0:
        selected_shipping = order_data.get("shipping_method")
        if selected_shipping in shipping_options:
            shipping_option = shipping_options[selected_shipping]
            
            # Base shipping cost
            shipping_cost = shipping_option["base_cost"]
            
            # Check if weight-based adjustment applies
            total_weight = sum(inventory[item["product_id"]].get("weight", 0) * item["quantity"] 
                              for item in order_data["items"] 
                              if item["product_id"] in inventory)
            
            if total_weight > shipping_option.get("standard_weight", 0):
                extra_weight = total_weight - shipping_option["standard_weight"]
                weight_tiers = shipping_option.get("weight_tiers", [])
                
                for tier in weight_tiers:
                    if extra_weight <= tier["max_weight"]:
                        shipping_cost += tier["additional_cost"]
                        break
                else:  # No matching tier found, use the highest tier
                    if weight_tiers:
                        shipping_cost += weight_tiers[-1]["additional_cost"]
            
            # Check if distance-based adjustment applies
            if "customer_location" in order_data and "distance_tiers" in shipping_option:
                customer_location = order_data["customer_location"]
                shipping_distance = calculate_shipping_distance(customer_location, shipping_option["origin_location"])
                
                for tier in shipping_option["distance_tiers"]:
                    if shipping_distance <= tier["max_distance"]:
                        shipping_cost += tier["additional_cost"]
                        break
                else:  # No matching tier found, use the highest tier
                    if shipping_option["distance_tiers"]:
                        shipping_cost += shipping_option["distance_tiers"][-1]["additional_cost"]
        else:
            # Default shipping cost if method not found
            shipping_cost = marketplace_settings.get("default_shipping_cost", 10.0)
    
    # Calculate tax if applicable
    if marketplace_settings.get("apply_tax", True):
        tax_rate = marketplace_settings.get("tax_rate", 0.0)
        if "customer_location" in order_data and "tax_by_region" in marketplace_settings:
            region = order_data["customer_location"].get("region")
            if region in marketplace_settings["tax_by_region"]:
                tax_rate = marketplace_settings["tax_by_region"][region]
        
        # Check if any items are tax-exempt
        taxable_amount = total_price
        for item in order_data["items"]:
            if item["product_id"] in inventory and inventory[item["product_id"]].get("tax_exempt", False):
                item_price = inventory[item["product_id"]]["price"] * item["quantity"]
                taxable_amount -= item_price
        
        tax_amount = taxable_amount * tax_rate
        
    # Process payment
    payment_status = "pending"
    if payment_info:
        payment_method = payment_info.get("method")
        
        if payment_method == "credit_card":
            # Credit card validation
            if not validate_credit_card(payment_info.get("card_details", {})):
                return {"status": "failed", "reason": "invalid_payment"}
                
            # Check if payment amount matches order total
            final_total = total_price + shipping_cost + tax_amount
            if abs(payment_info.get("amount", 0) - final_total) > 0.01:  # Allow small rounding differences
                return {"status": "failed", "reason": "payment_amount_mismatch"}
                
            # Process the payment (simulation)
            payment_status = "completed"
            
        elif payment_method == "paypal":
            # Validate PayPal transaction ID
            if not payment_info.get("transaction_id"):
                return {"status": "failed", "reason": "missing_transaction_id"}
                
            # Process PayPal payment (simulation)
            payment_status = "completed"
            
        elif payment_method == "store_credit":
            # Check if user has enough store credit
            available_credit = user_profile.get("store_credit", 0)
            final_total = total_price + shipping_cost + tax_amount
            
            if available_credit < final_total:
                return {"status": "failed", "reason": "insufficient_store_credit"}
                
            # Deduct store credit (simulation)
            payment_status = "completed"
            
        else:
            return {"status": "failed", "reason": "unsupported_payment_method"}
    else:
        return {"status": "failed", "reason": "missing_payment_info"}
    
    # Finalize order
    if payment_status == "completed":
        order_status = "confirmed"
        
        # Update inventory (simulation)
        for item in order_data["items"]:
            if item["product_id"] in inventory:
                inventory[item["product_id"]]["quantity"] -= item["quantity"]
        
        # Send notifications
        for notification in notification_queue:
            notification_service.send(notification)
            
        # Log successful order
        event_log.info(f"Order {order_data.get('order_id', 'unknown')} processed successfully")
        
        return {
            "status": order_status,
            "total": total_price,
            "shipping": shipping_cost,
            "tax": tax_amount,
            "final_total": total_price + shipping_cost + tax_amount,
            "discounts": applied_discounts,
            "payment_status": payment_status,
            "estimated_delivery": calculate_estimated_delivery(order_data, shipping_options)
        }
    else:
        return {"status": "failed", "reason": "payment_processing_failed"}

# Helper functions (simplified for example)
def validate_credit_card(card_details):
    # Simplified validation logic
    return True if card_details else False

def calculate_shipping_distance(location1, location2):
    # Simplified distance calculation
    return 100  # Default distance

def calculate_estimated_delivery(order_data, shipping_options):
    # Simplified delivery estimation
    return "3-5 business days"