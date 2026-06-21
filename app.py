import os
import subprocess
import shlex
import json
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)
current_player = None
is_launching = False  # Concurrency lock flag

def stop_current_audio():
    """Safely terminate any song currently playing"""
    global current_player
    if current_player:
        try:
            current_player.terminate()
            current_player.wait(timeout=1)
        except Exception:
            try:
                current_player.kill()
            except Exception:
                pass
        current_player = None

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/search', methods=['POST'])
def search_tracks():
    data = request.json
    search_query = data.get('query')
    
    if not search_query:
        return jsonify({"status": "error", "message": "No query provided"}), 400

    try:
        cmd = f"yt-dlp --flat-playlist --playlist-end 5 --default-search 'ytsearch' --dump-json {shlex.quote(search_query)}"
        output = subprocess.check_output(shlex.split(cmd), text=True)
        
        results = []
        for line in output.strip().split('\n'):
            if line:
                video_data = json.loads(line)
                results.append({
                    "id": video_data.get("id"),
                    "title": video_data.get("title"),
                    "duration": video_data.get("duration_string", "Unknown"),
                    "url": f"https://www.youtube.com/watch?v={video_data.get('id')}"
                })
        
        return jsonify({"status": "success", "results": results})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Search failed: {str(e)}"}), 500

@app.route('/play', methods=['POST'])
def play_audio():
    global current_player, is_launching
    
    # 1. Reject overlapping requests if a stream is already spinning up
    if is_launching:
        return jsonify({"status": "error", "message": "Another track is currently loading. Please wait a moment."}), 429

    data = request.json
    target_url = data.get('url')
    search_query = data.get('query')
    search_type = data.get('type', 'search')

    # Activate the lock
    is_launching = True
    stop_current_audio()

    try:
        # Resolve query string to stream URL if direct link isn't provided
        if not target_url and search_query:
            final_search = f"{search_query} music playlist" if search_type == 'genre' else search_query
            cmd = f"yt-dlp --no-playlist --default-search 'ytsearch' --format 'bestaudio' -g {shlex.quote(final_search)}"
            target_url = subprocess.check_output(shlex.split(cmd), text=True).strip()

        if not target_url:
            is_launching = False
            return jsonify({"status": "error", "message": "Could not extract stream link."}), 404

        # Resolve direct YouTube link to the raw audio stream URL
        if "watch?v=" in target_url:
            stream_cmd = f"yt-dlp --format 'bestaudio' -g {shlex.quote(target_url)}"
            target_url = subprocess.check_output(shlex.split(stream_cmd), text=True).strip()

        # 2. THE CRITICAL GUARD: Kill anything that managed to start while we were waiting on yt-dlp
        stop_current_audio()

        # Fire up mpv headless
        mpv_cmd = f"mpv --no-video --volume=85 {shlex.quote(target_url)}"
        current_player = subprocess.Popen(shlex.split(mpv_cmd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        # Release lock on success
        is_launching = False
        return jsonify({"status": "success"})

    except Exception as e:
        is_launching = False # Ensure lock releases if yt-dlp throws an error
        return jsonify({"status": "error", "message": f"Playback failed: {str(e)}"}), 500

@app.route('/stop', methods=['POST'])
def stop_audio():
    global is_launching
    is_launching = False
    stop_current_audio()
    return jsonify({"status": "success", "message": "Playback stopped."})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=9080, debug=True)
