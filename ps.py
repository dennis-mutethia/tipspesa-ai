import requests
import re
from bs4 import BeautifulSoup

def trigger_stk_push(order_tracking_id: str, phone_number: str):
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

    print(f'✓ Hidden fields found: {list(payload.keys())}')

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

    print(f'✓ CSRF token: {payload.get("__RequestVerificationToken", "")[:30]}...')
    print(f'✓ Phone: {phone}')
    print(f'✓ OrderTrackingId: {payload.get("OrderTrackingId")}')
    
    print(payload)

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

    print(f'✓ Status code: {post_resp.status_code}')
    print(f'✓ Response: {post_resp.text[:500]}')
    return post_resp


if __name__ == '__main__':

    trigger_stk_push(
        order_tracking_id='4b61f838-0d87-40f5-8220-da5e41ea4bd1',
        phone_number='0105565532',
    )