# Send video: ffmpeg -f avfoundation -framerate 30 -video_size 1280x720 -i "0:0" -c:v libx264 -preset veryfast -tune zerolatency -b:v 2000k -maxrate 2000k -bufsize 4000k -pix_fmt yuv420p -g 60 -c:a aac -b:a 128k -ar 48000 -f flv "rtmps://dji-mini4-pro-4mof9tgk.rtmp.livekit.cloud/x/th3mpQHt7wie"

# Send file 
ffmpeg -re -stream_loop -1 -i drone_video.mp4 -c:v libx264 -preset veryfast -tune zerolatency -b:v 2000k -maxrate 2000k -bufsize 4000k -pix_fmt yuv420p -g 60 -c:a aac -b:a 128k -ar 48000 -f flv "rtmps://dji-mini4-pro-4mof9tgk.rtmp.livekit.cloud/x/th3mpQHt7wie"