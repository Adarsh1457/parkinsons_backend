from flask import jsonify


def success(data=None, message="Success", status=200):
    return jsonify({"success": True, "message": message, "data": data}), status


def error(message="Error", status=400, details=None):
    return jsonify({"success": False, "message": message, "details": details}), status
