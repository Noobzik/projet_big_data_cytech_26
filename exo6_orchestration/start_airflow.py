"""Start Airflow standalone with an admin password that no log shows.

On its first start, ``airflow standalone`` generates the password of the
``admin`` user and prints it, so the container log would hold it. This
script first writes a random password into the Airflow home, in the file that
the simple auth manager reads, and prints nothing. Airflow then finds the
password and does not print it.
"""

import json
import os
import secrets

PASSWORD_FILE = "simple_auth_manager_passwords.json.generated"


def ensure_admin_password(home):
    """Write a random admin password unless the password file exists.

    Parameters
    ----------
    home : str
        Airflow home directory, which holds the password file.

    Returns
    -------
    bool
        True when this call created the file, False when it already existed.
    """
    path = os.path.join(home, PASSWORD_FILE)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(descriptor, "w") as file:
        json.dump({"admin": secrets.token_urlsafe(24)}, file)
        file.write("\n")
    return True


def main():
    """Prepare the password, then replace this process with Airflow."""
    ensure_admin_password(os.environ["AIRFLOW_HOME"])
    os.execvp("airflow", ["airflow", "standalone"])


if __name__ == "__main__":
    main()
