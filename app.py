import os
import subprocess
import shlex
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

# Keep track of the active background audio player process globally
current_player = None

def stop_current_audio():
    """Safely terminate any song currently playing"""
    global current_player
    if current_player:
        try:
            current_player.terminate()
            current_player.wait(timeout=2)
        except Exception:
            try:
                current_player.kill()
            except Exception:
                pass
        current_player = None

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/play', methods=['POST'])
def play_audio():
    global current_player
    data = request.json
    search_query = data.get('query')
    search_type = data.get('type', 'search')

    if not search_query:
        return jsonify({"status": "error", "message": "No query provided"}), 400

    # If user selected a genre, append the word "music" or "playlist" to improve YouTube's search accuracy
    if search_type == 'genre':
        final_search = f"{search_query} music playlist"
    else:
        final_search = search_query

    # Kill any active audio before starting the next track
    stop_current_audio()

    try:
        # Construct the shell execution string safely
        # yt-dlp searches youtube and prints the best raw audio stream URL
        # mpv intercepts that URL and plays it headless over the default audio device
        cmd = f"yt-dlp --no-playlist --default-search 'ytsearch' --format 'bestaudio' -g {shlex.quote(final_search)}"
        
        # Run yt-dlp to get the stream URL
        stream_url = subprocess.check_output(shlex.split(cmd), text=True).strip()

        if not stream_url:
            return jsonify({"status": "error", "message": "No stream found for this query."}), 404

        # Fire up mpv in the background to play the raw audio stream URL
        mpv_cmd = f"mpv --no-video --volume=85 {shlex.quote(stream_url)}"
        current_player = subprocess.Popen(shlex.split(mpv_cmd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        return jsonify({"status": "success", "playing": search_query})

    except Exception as e:
        return jsonify({"status": "error", "message": f"Execution failed: {str(e)}"}), 500

@app.route('/stop', methods=['POST'])
def stop_audio():
    stop_current_audio()
    return jsonify({"status": "success", "message": "Playback stopped."})

if __name__ == '__main__':
    # Use standard HTTP port 8080 since we don't have OAuth redirect locks anymore!
    app.run(host='0.0.0.0', port=9080, debug=True)
