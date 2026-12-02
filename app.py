import sqlite3

import pandas as pd
import streamlit as st

import streamlit as st

st.title("Accounting Management Application")

# Balances after CALL TRANSFER (1, 2, 10) and CALL TRANSFER (3, 4, 50)
accounts = {
    1: 90,
    2: 210,
    3: 50,
    4: 1050,
    5: 1000,
}

account = st.selectbox("Select Account ID", list(accounts))
st.metric("Account Balance", f"${accounts[account]:,.2f}")
st.metric("Total Account Balances", f"${sum(accounts.values()):,.2f}")

SCHEMA = """
DROP VIEW IF EXISTS ADAPTED_LOG;
DROP TRIGGER IF EXISTS SIMPLE_LOG_TRG;
DROP TABLE IF EXISTS TRANSACTIONS;
DROP TABLE IF EXISTS SIMPLE_LOG;
DROP TABLE IF EXISTS ACCOUNTS;

CREATE TABLE ACCOUNTS (
    AccountID      INTEGER PRIMARY KEY,
    AccountBalance NUMERIC NOT NULL CHECK (AccountBalance > 0)
);

CREATE TABLE SIMPLE_LOG (
    LogID                INTEGER PRIMARY KEY,
    AccountID            INTEGER NOT NULL,
    OldAccountBalance    NUMERIC NOT NULL,
    NewAccountBalance    NUMERIC NOT NULL,
    TransactionTimeStamp TEXT NOT NULL
);

CREATE TABLE TRANSACTIONS (
    TransactionID        INTEGER PRIMARY KEY,
    AccountID            INTEGER NOT NULL REFERENCES ACCOUNTS (AccountID),
    TransactionType      TEXT NOT NULL CHECK (TransactionType IN ('C', 'D')),
    TransactionTimeStamp TEXT
);

CREATE TRIGGER SIMPLE_LOG_TRG
AFTER UPDATE OF AccountBalance ON ACCOUNTS
FOR EACH ROW
BEGIN
    INSERT INTO SIMPLE_LOG
    VALUES ((SELECT COALESCE(MAX(LogID), 0) + 1 FROM SIMPLE_LOG),
            NEW.AccountID, OLD.AccountBalance, NEW.AccountBalance,
            CURRENT_TIMESTAMP);
END;

CREATE VIEW ADAPTED_LOG AS
SELECT LogID,
       AccountID,
       NewAccountBalance - OldAccountBalance AS TransferredAmount,
       TransactionTimeStamp
FROM SIMPLE_LOG;
"""

SEED = [(1, 100), (2, 200), (3, 100), (4, 1000), (5, 1000)]


def reset_db(conn):
    conn.executescript(SCHEMA)
    for acct_id, balance in SEED:
        conn.execute("INSERT INTO ACCOUNTS VALUES (?, ?)", (acct_id, balance))
        conn.execute(
            "INSERT INTO TRANSACTIONS VALUES (?, ?, 'C', CURRENT_TIMESTAMP)",
            (acct_id, acct_id),
        )
        conn.execute(
            "INSERT INTO SIMPLE_LOG VALUES (?, ?, 0, ?, CURRENT_TIMESTAMP)",
            (acct_id, acct_id, balance),
        )
    conn.commit()


def transfer(conn, account_from, account_to, amount):
    """Python version of the TRANSFER procedure from Question 2a."""
    if account_from == account_to:
        raise ValueError("Sender and receiver must be different accounts.")
    if amount <= 0:
        raise ValueError("Transfer amount must be positive.")

    with conn:  # commits on success, rolls back everything on error
        # 1. Debit transaction
        new_id = conn.execute(
            "SELECT COALESCE(MAX(TransactionID), 0) + 1 FROM TRANSACTIONS"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO TRANSACTIONS VALUES (?, ?, 'D', CURRENT_TIMESTAMP)",
            (new_id, account_from),
        )
        # 2. Subtract from sender (trigger logs to SIMPLE_LOG)
        conn.execute(
            "UPDATE ACCOUNTS SET AccountBalance = AccountBalance - ? "
            "WHERE AccountID = ?",
            (amount, account_from),
        )
        # 3. Credit transaction
        new_id = conn.execute(
            "SELECT COALESCE(MAX(TransactionID), 0) + 1 FROM TRANSACTIONS"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO TRANSACTIONS VALUES (?, ?, 'C', CURRENT_TIMESTAMP)",
            (new_id, account_to),
        )
        # 4. Add to receiver (trigger logs to SIMPLE_LOG)
        conn.execute(
            "UPDATE ACCOUNTS SET AccountBalance = AccountBalance + ? "
            "WHERE AccountID = ?",
            (amount, account_to),
        )


@st.cache_resource
def get_conn():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    reset_db(conn)
    return conn


def show(conn, title, query):
    st.subheader(title)
    st.dataframe(pd.read_sql_query(query, conn), use_container_width=True)


st.title("ISA 345 Accounting System: Transfer App")
st.caption("Python version of the Assignment #5, Question 2 database.")

conn = get_conn()
ids = [row[0] for row in conn.execute("SELECT AccountID FROM ACCOUNTS")]

with st.form("transfer_form"):
    st.subheader("Make a transfer")
    col1, col2, col3 = st.columns(3)
    from_id = col1.selectbox("From account", ids, index=0)
    to_id = col2.selectbox("To account", ids, index=1)
    amount = col3.number_input("Amount ($)", min_value=0.01, value=10.0, step=1.0)
    submitted = st.form_submit_button("CALL TRANSFER")

if submitted:
    try:
        transfer(conn, from_id, to_id, amount)
        st.success(f"Transferred ${amount:,.2f} from account {from_id} to {to_id}.")
    except (ValueError, sqlite3.IntegrityError) as err:
        st.error(f"Transfer failed and was rolled back: {err}")

if st.button("Reset data to the A5Q2.sql starting state"):
    reset_db(conn)
    st.rerun()

show(conn, "ACCOUNTS", "SELECT * FROM ACCOUNTS")
show(conn, "TRANSACTIONS", "SELECT * FROM TRANSACTIONS")
show(conn, "ADAPTED_LOG (view on SIMPLE_LOG)", "SELECT * FROM ADAPTED_LOG")
