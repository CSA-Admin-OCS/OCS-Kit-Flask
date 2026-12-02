import base64
import os
from werkzeug.utils import secure_filename
from __init__ import app

# A username and a picture filename are chosen by the account, and both end up in file paths. Every file operation
# on pictures gets its path from picture_path(), so that neither can reach outside the uploads folder, whatever is
# already stored. model/user.py also refuses new ones that are not plain names.

SHARED_FOLDER = 'default'   # uploads/default/ holds the picture everyone starts with, so no account may own it


def is_plain_name(name):
    """A single file or folder name, which cannot lead anywhere but directly inside the folder it is put in."""
    return (isinstance(name, str) and name not in ('', '.', '..') and '/' not in name and '\\' not in name
            and not any(ord(character) < 32 or ord(character) == 127 for character in name))


def picture_path(uid, filename=None):
    """uploads/<uid> or uploads/<uid>/<filename>, or None unless that really is inside the uploads folder: both are
    plain names, the folder is not the shared one, and no symbolic link on the way leads somewhere else."""
    names = [uid] if filename is None else [uid, filename]
    if not all(is_plain_name(name) for name in names) or uid.casefold() == SHARED_FOLDER:
        return None
    path = os.path.join(os.path.realpath(app.config['UPLOAD_FOLDER']), *names)
    return path if os.path.realpath(path) == path else None


def pfp_base64_decode(user_id, user_pfp):
    """
    Reads a user's profile picture from the server.

    This function reads a user's profile picture from the server and returns the image as a base64 encoded string.
    If the user does not have a profile picture set, the function returns None.

    Parameters:
    - user_id (str): The unique identifier for the user.
    - user_pfp (str): The filename of the user's profile picture.

    Returns:
    - str: The base64 encoded image if the user has a profile picture; otherwise, None.
    """
    img_path = picture_path(user_id, user_pfp)
    if img_path is None:
        return None
    try:
        with open(img_path, 'rb') as img_file:
            base64_encoded = base64.b64encode(img_file.read()).decode('utf-8')
        return base64_encoded
    except Exception as e:
        print(f'An error occurred while reading the profile picture: {str(e)}')
        return None

def pfp_base64_upload(base64_image, user_uid):
    """
    Uploads a base64 encoded image as a profile picture for a user.

    This function decodes a base64 encoded image and saves it to a secure location on the server.
    It organizes images by storing each user's image in a separate directory within the UPLOAD_FOLDER.
    This approach helps to avoid filename conflicts and ensures better organization of files.

    Parameters:
    - base64_image (str): The base64 encoded image to be uploaded.
    - user_uid (str): The unique identifier for the user.

    Returns:
    - str: The filename of the saved image if the upload is successful; otherwise, None.
    """
    try:
        image_data = base64.b64decode(base64_image)
        filename = secure_filename(f'{user_uid}.png')
        user_dir, file_path = picture_path(user_uid), picture_path(user_uid, filename)
        if user_dir is None or file_path is None:
            return None
        os.makedirs(user_dir, exist_ok=True)
        with open(file_path, 'wb') as img_file:
            img_file.write(image_data)
        return filename 
    except Exception as e:
        print (f'An error occurred while updating the profile picture: {str(e)}')
        return None
    
def pfp_file_delete(user_uid, filename):
    """
    Deletes the profile picture file from the server.

    This function removes a file from the server's filesystem. It is typically used to delete profile pictures
    when a user updates their image or removes it entirely.

    Parameters:
    - user_uid (str): The unique identifier for the user.
    - filename (str): The name of the file to be deleted.

    Returns:
    - bool: True if the file was deleted successfully; otherwise, False.
    """
    try:
        img_path = picture_path(user_uid, filename)
        # not one of this account's files: nothing to remove here, and the caller then forgets the stored name
        if img_path and os.path.exists(img_path):
            os.remove(img_path)
        # Success is when the file does not exist after calling this function
        return True 
    except Exception as e:
        print(f'An error occurred while deleting the profile picture: {str(e)}')
        # Failure is when the file still existes, likely a permissions issue
        return False