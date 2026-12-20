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
import tempfile

PASSWORD_FILE = "simple_auth_manager_passwords.json.generated"


def ensure_admin_password(home):
    """Write a random admin password unless the password file exists.

    The password is written to a temporary file of mode 0600 in the same
    directory, then renamed to the password file, so an interrupted first
    start leaves no partial password file.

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
    if os.path.exists(path):
        return False
    descriptor, temporary = tempfile.mkstemp(dir=home, prefix=PASSWORD_FILE)
    try:
        with os.fdopen(descriptor, "w") as file:
            json.dump({"admin": secrets.token_urlsafe(24)}, file)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise
    return True


def main():
    """Prepare the password, then replace this process with Airflow."""
    ensure_admin_password(os.environ["AIRFLOW_HOME"])
    os.execvp("airflow", ["airflow", "standalone"])


if __name__ == "__main__":
    main()
