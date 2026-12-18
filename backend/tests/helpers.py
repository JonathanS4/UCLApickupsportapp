# Shared by the test files: signing up fake UCLA students without a real inbox.
# conftest.py replaces the email sender, so every code that would have been emailed lands in client.codes.


def email_for(username):
    return username.lower().replace(" ", "") + "@g.ucla.edu"


def last_code(client, email):
    return [code for to, code in client.codes if to == email][-1]


# Sign up and enter the emailed code. Returns the verify response (it has the token),
# or the signup response if signup itself was refused.
def register(client, username, password="password123", email=None):
    email = email or email_for(username)
    r = client.post("/auth/signup", json={"username": username, "email": email, "password": password})
    if r.status_code != 201:
        return r
    return client.post("/auth/verify", json={"email": email, "code": last_code(client, email)})
