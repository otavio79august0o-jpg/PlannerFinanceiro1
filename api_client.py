import requests, json

class LicensingAPI:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip('/')

    def set_base(self, base_url: str):
        self.base_url = base_url.rstrip('/')

    def login(self, username: str, password: str):
        try:
            r = requests.post(self.base_url + '/login', json={'username': username, 'password': password}, timeout=20)
            if r.status_code == 200:
                data = r.json()
                return True, 'OK', data.get('auth_code')
            return False, f'{r.status_code}: {r.text}', None
        except Exception as e:
            return False, str(e), None

    def claim_auth(self, auth_code: str, installation_id: str):
        try:
            r = requests.post(self.base_url + '/claim-auth', json={'auth_code': auth_code, 'installation_id': installation_id}, timeout=20)
            if r.status_code == 200:
                data = r.json()
                return True, 'OK', data.get('refresh_token')
            return False, f'{r.status_code}: {r.text}', None
        except Exception as e:
            return False, str(e), None

    def renew(self, refresh_token: str):
        try:
            headers = {'Authorization': f'Bearer {refresh_token}', 'Content-Type': 'application/json'}
            r = requests.post(self.base_url + '/renew', headers=headers, json={}, timeout=20)
            if r.status_code == 200:
                return True, 'OK'
            return False, f'{r.status_code}: {r.text}'
        except Exception as e:
            return False, str(e)
