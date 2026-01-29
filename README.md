## Japi - timers for Jellyfin.

This little tool came about because Jellyfin does not have a timer that you can
set to automatically stop media playback after a certain amount of time has passed.
This feature does exist in Plex, but I don't always use Plex and whenver I use Jellyfin
I miss this feature.

## Why though?

When I go to bed and turn on a movie to fall asleep too, I don't want the movie to run in it's entirety. So I put a sleep timer on for 30 min or so and then the movie will stop and the TV turns off because I have the same timer set on the TV.

## The solution?

It started off as a simple Python script just to see if I could use the API of Jellyfin to stop
playback, which was a success. About two seconds after the inital tests I realized I didn't want
to have to use a terminal on my phone to run a script just to set a sleep timer and then execute
the script. So it developed into this little webgui that shows you the current active sessions and if there is any media playback going on. You can either stop the playback right away or set a timer for a number of predefined minutes.

## Screenshots
Sessions
<img width="1248" height="413" alt="Screenshot 2026-01-29 at 07 28 01" src="https://github.com/user-attachments/assets/09dcde7f-b097-4269-afa0-dcee1dc4723d" />

Someone playback going on
<img width="1232" height="505" alt="Screenshot 2026-01-29 at 07 28 42" src="https://github.com/user-attachments/assets/268be3ad-662e-4c75-98b4-c8050c4c3633" />

Timer set
<img width="1233" height="559" alt="Screenshot 2026-01-29 at 07 29 06" src="https://github.com/user-attachments/assets/75ba396f-6a5e-49bc-af69-c0ac04092312" />

## How do I run it?
There's two ways you can get this up and going.

### Docker-compose
1) edit docker-compose.yaml and replace the two environment variables with real information. You'll need an API key which you create in Jellyfin using a server admin account (the first account you make is a server admin) and the URL.
2) Also decide whether or not you are going to use the Traefik labels or expose the port.
3) docker-compose build --no-cache ; docker-compose up -d

If all went well you can visit http://[your ip]:5000, or alternatively https://japi.domain.tld/ and you should be greeted with some basic info about any active session, the japi session should be there even if no other user shows up.

### Run it.
1) python3 -m venv .venv
2) source .venv/bin/activate
3) pip install -r requirements.txt
4) python3 app.py

If you visit http://[your ip]:5000 you should be greeted with some basic info about any active session, the japi session should be there evn if no other user shows up.

### Update it.
I doubt this will see to many updates but here goes. There is a .gitignore that excludes docker-compose.yaml file, so you should just be able to do this.

### docker-compose
1) git pull
2) docker-compose down
3) docker-compose build --no-cache
4) docker-compose up -d

### Run it.
1) git pull
2) python3 -m venv .venv
3) source .venv/bin/activate
4) pip install -r requirements.txt
5) python3 app.py

## Quirks and stuff
It seems that both the Android and iPhone clients don't really care that they are told to stop the session, it worked 1/10 times for me during testing. The Android TV client respects being told to stop, so does the Webclient. I don't have any other devices to test on so not sure how the Apple TV client works in this regard.
