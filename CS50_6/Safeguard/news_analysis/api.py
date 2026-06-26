"""
api.py — Flask Blueprint endpoint registration
"""
from flask import Blueprint, jsonify

news_analysis_bp = Blueprint('news_analysis', __name__)

@news_analysis_bp.route('/status', methods=['GET'])
def get_status():
    return jsonify({"status": "news analysis module is running"})
