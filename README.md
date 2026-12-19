# BLACK PHANTOMS — Bank Management System (College Project)

BLACK PHANTOMS is a Python + Flask educational banking simulator with customer and admin portals. It does **not** connect to real banks, payment networks, cards, or real money.

## Features

- Registration and login/logout with Werkzeug password hashing
- Customer/admin role separation and protected admin routes
- Customer dashboard, profile update and savings/current account selection
- Simulated deposits, withdrawals and account-to-account transfers
- Balance checks, transaction history, unique references and CSV statement download
- Admin dashboard with customer/account counts, balances and transaction summaries
- Admin customer search and account activation/deactivation
- Admin transaction monitoring and login/activity logs
- SQLite database created automatically

## Requirements

- Python 3.10+
- pip

## Run locally

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

pip install -r requirements.txt
flask --app app create-admin
flask --app app run
```

Open http://127.0.0.1:5000

## Demo accounts

- Customer: `demo` / `Demo@12345` (starts with a simulated balance of 5000.00)
- Admin: `Avishkar` / `Avishkar@1`

The `create-admin` command creates or resets the administrator as `Avishkar`. Change the default password for your own installation by setting `ADMIN_PASSWORD` before running `flask --app app create-admin`. Change `SECRET_KEY` to a long random value before deployment.

## GitHub upload

```bash
git init
git add .
git commit -m "Initial Bank Management System"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```

Do not commit real customer data, database files, passwords, API keys, or production secrets. The included credentials are demo-only.

## Important project limitations

This is a learning/demo project, not production banking software. OTP/email delivery is not connected; login verification uses username/password. Deposits and withdrawals are simulated ledger entries. For a real financial system, use regulated payment/banking providers, strong multi-factor authentication, HTTPS, CSRF protection, security review, database backups, monitoring and professional compliance review.


## Branding and leadership
- Bank/project brand: BLACK PHANTOMS
- Chairman: Anshul
- Board members: Avishkar, Dhanya, Bhagyashree, Dhanashri
- The supplied BLACK PHANTOM crest is included at `static/black-phantoms-logo.png`.
