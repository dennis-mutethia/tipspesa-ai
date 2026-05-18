import logging
import os
import re
import requests
import uuid

from bs4 import BeautifulSoup

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

class Pesapal:
    def __init__(self):
        # Pesapal credentials
        load_dotenv()
        self.consumer_key = os.getenv('PESAPAL_CONSUMER_KEY')
        self.consumer_secret = os.getenv('PESAPAL_CONSUMER_SECRET')
        self.base_url = 'https://pay.pesapal.com/v3/api' 
        self.callback_url = 'https://tp-investor.vercel.app/account'  #Redirect back after payment URL
        self.ipn_url = 'https://tp-investor.vercel.app/pesapal-ipn'  # IPN (Instant Payment Notification) URL
        # Headers
        self.headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
        self.authenticate()

    def authenticate(self):
        url = f'{self.base_url}/Auth/RequestToken'

        # Prepare the data to be sent
        data = {
            "consumer_key": self.consumer_key,
            "consumer_secret": self.consumer_secret
        }

        try:
            # Make the POST request
            response = requests.post(
                url, headers=self.headers, 
                json=data,
                timeout=10
            )

            # Check if the request was successful
            if response.status_code == 200:
                response_json = response.json()
                token = response_json.get('token')
                self.headers['Authorization'] = f'Bearer {token}'
                return response_json
            else:
                logging.warning(response.text) 
                return None
            
        except Exception as e:
            logging.error("Pesapal.authenticate failed: %s", e)
            return None

    def register_IPN_URL(self):
        url = f'{self.base_url}/URLSetup/RegisterIPN'

        # Prepare the data to be sent
        data = {
            "url": self.ipn_url,
            "ipn_notification_type": "POST"
        }

        try:
            # Make the POST request
            response = requests.post(
                url, headers=self.headers, 
                json=data,
                timeout=10
            )

            # Check if the request was successful
            if response.status_code == 200:
                response_json = response.json()
                return response_json
            else:
                logger.warning(response.text) 
                return None
            
        except Exception as e:
            logging.error("Pesapal.register_ipn_url failed: %s", e)
            return None

    def get_IPN_list(self):
        url = f'{self.base_url}/URLSetup/GetIpnList'

        try:
            # Make a GET request request
            response = requests.get(
                url, 
                headers=self.headers, 
                timeout=10
            )

            # Check if the request was successful
            if response.status_code == 200:
                response_json = response.json()
                return response_json
            else:
                logging.warning(response.text) 
                return None
            
        except Exception as e:
            logging.error("Pesapal.gaet_IPN_list failed: %s", e)
            return None 
    
    def submit_order_request(self, phone, amount):
        url = f'{self.base_url}/Transactions/SubmitOrderRequest'

        # Prepare the data to be sent
        id = str(uuid.uuid4())
        # amount = round(amount/0.97, 2)

        data = {
            "id": id,
            "currency": "KES",
            "amount": amount,
            "description": "Payment For Premium Tips",
            "callback_url": self.callback_url,
            "notification_id": "e62ea910-b111-4e3a-b114-da5ecda8b7c6",
            "billing_address": {
                "phone_number": phone
            }
        }
        try:
            # Make the POST request
            response = requests.post(
                url, 
                headers=self.headers, 
                json=data,
                timeout=19
            )

            # Check if the request was successful
            if response.status_code == 200:
                response_json = response.json()
                return response_json
            else:
                logging.warning(response.text) 
                return None
            
        except Exception as e:
            logging.error("Pesapal.submit_order_request failed: %s", e)
            return None 
    
    def get_transaction_status(self, order_tracking_id):
        url = f'{self.base_url}/Transactions/GetTransactionStatus?orderTrackingId={order_tracking_id}'
        try:
            # Make the POST request
            response = requests.get(
                url, 
                headers=self.headers,
                timeout=10)

            # Check if the request was successful
            if response.status_code == 200:
                response_json = response.json()
                return response_json
            else:
                logging.warning(response.text) 
                return None
            
        except Exception as e:
            logging.error("Pesapal.authenticate failed: %s", e)
            return None 
        

    def trigger_stk_push(self, order_tracking_id: str, phone_number: str):
        session = requests.Session()

        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
        })

        # ── Step 1: GET iframe ──
        iframe_url = f'https://pay.pesapal.com/iframe/PesapalIframe3/Index?OrderTrackingId={order_tracking_id}'
        get_resp = session.get(iframe_url)
        get_resp.raise_for_status()

        # Parse ALL hidden fields from the form — send exactly what the browser sends
        soup = BeautifulSoup(get_resp.text, 'html.parser')
        form = soup.find('form', {'id': 'makePayment'})

        if not form:
            raise Exception('Could not find payment form in response')

        # Start with every hidden input in the form
        payload = {}
        for inp in form.find_all('input', {'type': 'hidden'}):
            name = inp.get('name')
            value = inp.get('value', '')
            if name:
                payload[name] = value

        # Clean phone → 7XXXXXXXX
        phone = re.sub(r'^(\+254|254|0)', '', phone_number)

        # Override / add the fields specific to M-Pesa STK
        payload.update({
            'paym':                     'pmpesake',
            'PhoneNumber1':             phone,
            'countrycode1':             '+254',
            'paymentMethodId-pmpesake': '1',
            'mstep1':                   'mobilestep2',
            'PaymentStep':              '',
            'hidepmpesakeProceedBtn':   '0',
            'stkacc1':                  '',
            # Airtel fields (send empty so server doesn't complain about missing keys)
            'PhoneNumber2':             '',
            'countrycode2':             '+254',
            'paymentMethodId-pairtelke': '2',
            'mstep2':                   'mobilestep2',
            'hidepairtelkeProceedBtn':  '0',
            'stkacc2':                  '',
            # Card fields (send empty)
            'firstname':                '',
            'lastname':                 '',
            'emailaddress':             '',
            'countrycode':              '',
            'cphonenumber':             '',
            'line1':                    '',
            'line2':                    '',
            'cityname':                 '',
            'postalcode':               '',
            'CardNumber':               '',
            'expiryMonth':              '',
            'expiryYear':               '',
            'cvv':                      '',
            'acceptterms':              'false',
            # Security/tracking (send empty)
            'requestId':                '',
            'requestIdMsg':             '',
            'recaptcha_token':          '',
            'cf-turnstile-response':    '',
            'EventsTracker':            '',
        })

        # ── Step 2: POST ──
        session.headers.update({
            'Content-Type':     'application/x-www-form-urlencoded',
            'Referer':          iframe_url,
            'X-Requested-With': 'XMLHttpRequest',
            'Origin':           'https://pay.pesapal.com',
        })

        post_resp = session.post(
            'https://pay.pesapal.com/iframe/PesapalIframe3/API',
            data=payload
        )

        return post_resp
