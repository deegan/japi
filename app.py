from flask import Flask, jsonify, request, render_template
import requests
import os
import logging
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.executors.pool import ThreadPoolExecutor
import atexit

app = Flask(__name__)

# Enhanced logging configuration
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Set specific log levels for different modules
logging.getLogger('apscheduler').setLevel(logging.INFO)
logging.getLogger('sqlalchemy.engine').setLevel(logging.WARNING)
logging.getLogger('urllib3').setLevel(logging.WARNING)

# Add request logging
import time
from datetime import datetime

@app.before_request
def log_request_info():
    """Log incoming request details"""
    logger.info(f"🌐 {request.method} {request.path} from {request.remote_addr}")
    if request.args:
        logger.debug(f"📋 Query params: {dict(request.args)}")
    if request.content_type == 'application/json' and request.get_json(silent=True):
        logger.debug(f"📦 JSON payload: {request.get_json()}")

@app.after_request  
def log_response_info(response):
    """Log response details and timing"""
    logger.info(f"📤 Response: {response.status_code} for {request.method} {request.path}")
    return response

# Configuration from environment variables
JELLYFIN_URL = os.environ.get('JELLYFIN_URL', "http://jellyfin:8086")
JELLYFIN_API_KEY = os.environ.get('JELLYFIN_API_KEY', "create-me-in-jellyfin")

# Configure APScheduler
jobstores = {
    'default': SQLAlchemyJobStore(url='sqlite:///jobs.sqlite')
}
executors = {
    'default': ThreadPoolExecutor(20)
}
job_defaults = {
    'coalesce': False,
    'max_instances': 1
}

# Initialize scheduler
scheduler = BackgroundScheduler(
    jobstores=jobstores, 
    executors=executors, 
    job_defaults=job_defaults,
    timezone='UTC'
)

def get_active_sessions():
    """Get all active Jellyfin sessions"""
    headers = {'X-Emby-Token': JELLYFIN_API_KEY}
    try:
        response = requests.get(f'{JELLYFIN_URL}/Sessions', headers=headers, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to get sessions: {e}")
        return None

def stop_playback(session_id):
    """Stop playback for a specific session"""
    headers = {'X-Emby-Token': JELLYFIN_API_KEY}
    
    # Try pause first, then stop - some clients handle this better
    pause_url = f'{JELLYFIN_URL}/Sessions/{session_id}/Playing/Pause'
    stop_url = f'{JELLYFIN_URL}/Sessions/{session_id}/Playing/Stop'
    
    try:
        # First pause the playback
        logger.info(f"Sending pause request to: {pause_url}")
        pause_response = requests.post(pause_url, headers=headers, timeout=10)
        logger.info(f"Pause response: Status {pause_response.status_code}")
        
        # Then stop the playback
        logger.info(f"Sending stop request to: {stop_url}")
        stop_response = requests.post(stop_url, headers=headers, timeout=10)
        logger.info(f"Stop response: Status {stop_response.status_code}")
        
        # Try forcefully terminating the session with DELETE
        delete_session_url = f'{JELLYFIN_URL}/Sessions/{session_id}'
        logger.info(f"Sending DELETE session request to: {delete_session_url}")
        delete_response = requests.delete(delete_session_url, headers=headers, timeout=10)
        logger.info(f"DELETE session response: Status {delete_response.status_code}")
        
        # Try sending a message to the client
        message_url = f'{JELLYFIN_URL}/Sessions/{session_id}/Message'
        message_data = {
            'Text': 'Playback stopped remotely',
            'Header': 'Remote Control'
        }
        logger.info(f"Sending message to client: {message_url}")
        message_response = requests.post(message_url, headers=headers, json=message_data, timeout=10)
        logger.info(f"Message response: Status {message_response.status_code}")
        
        return True
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to stop playback for session {session_id}: {e}")
        if hasattr(e, 'response') and e.response is not None:
            logger.error(f"Response status: {e.response.status_code}, Response body: {e.response.text}")
        return False

def scheduled_stop_playback(username):
    """Scheduled job function to stop playback for a user"""
    logger.info(f"⏰ TIMER TRIGGERED: Executing scheduled stop for {username}")
    
    # Get active sessions and stop the user's playback
    logger.debug(f"🔍 Fetching active sessions for timer execution...")
    sessions = get_active_sessions()
    if not sessions:
        logger.error(f"❌ Failed to get sessions for scheduled stop of {username}")
        return
    
    logger.debug(f"📊 Found {len(sessions)} total sessions, filtering for {username}")
    target_sessions = []
    for session in sessions:
        user_match = session.get('UserName') == username
        is_playing = session.get('NowPlayingItem') is not None
        
        logger.debug(f"📺 Session {session.get('Id')}: user={session.get('UserName')}, playing={is_playing}")
        
        if user_match and is_playing:
            target_sessions.append(session)
    
    if not target_sessions:
        logger.warning(f"⚠️ No active playback found for scheduled stop of {username}")
        return
    
    # Stop all matching sessions
    logger.info(f"🎯 Found {len(target_sessions)} active sessions for {username}, stopping...")
    stopped_count = 0
    for session in target_sessions:
        session_id = session['Id']
        playing = session.get('NowPlayingItem', {}).get('Name', 'Unknown')
        device = session.get('DeviceName', 'Unknown')
        
        logger.info(f"🛑 Timer executing stop for {username}: {playing} on {device}")
        
        if stop_playback(session_id):
            stopped_count += 1
            logger.info(f"✅ Successfully stopped session {session_id}")
        else:
            logger.error(f"❌ Failed to stop session {session_id}")
    
    logger.info(f"🏁 Timer execution completed for {username}: stopped {stopped_count}/{len(target_sessions)} session(s)")

def get_job_id(username):
    """Generate consistent job ID for a username"""
    return f"stop_{username}"

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({'status': 'healthy', 'scheduler_running': scheduler.running}), 200

@app.route('/schedule_stop/<username>', methods=['POST'])
def schedule_stop(username):
    """Schedule a stop for the specified user after X minutes"""
    logger.info(f"📅 Timer schedule request for {username}")
    
    data = request.get_json() or {}
    minutes = data.get('minutes')
    logger.debug(f"📝 Received minutes parameter: {minutes}")
    
    if not minutes:
        logger.warning(f"❌ Missing minutes parameter for {username}")
        return jsonify({'error': 'minutes parameter required'}), 400
    
    try:
        minutes = int(minutes)
        if minutes <= 0:
            logger.warning(f"❌ Invalid minutes value for {username}: {minutes}")
            return jsonify({'error': 'minutes must be positive'}), 400
    except ValueError:
        logger.warning(f"❌ Non-numeric minutes value for {username}: {minutes}")
        return jsonify({'error': 'minutes must be a number'}), 400
    
    stop_time = datetime.now() + timedelta(minutes=minutes)
    job_id = get_job_id(username)
    logger.debug(f"⏱️ Calculated stop time: {stop_time}, job_id: {job_id}")
    
    # Remove existing job if it exists
    try:
        existing_job = scheduler.get_job(job_id)
        if existing_job:
            scheduler.remove_job(job_id)
            logger.info(f"♻️ Removed existing timer for {username}")
        else:
            logger.debug(f"ℹ️ No existing timer to remove for {username}")
    except Exception as e:
        logger.debug(f"🔍 No existing job to remove: {e}")
    
    # Schedule new job
    try:
        logger.info(f"📅 Creating new APScheduler job for {username}")
        job = scheduler.add_job(
            scheduled_stop_playback,
            'date',
            run_date=stop_time,
            args=[username],
            id=job_id,
            replace_existing=True
        )
        
        logger.info(f"✅ Timer scheduled successfully for {username} at {stop_time} (job_id: {job_id})")
        logger.debug(f"📊 Total active jobs: {len(scheduler.get_jobs())}")
        
        return jsonify({
            'message': f'Stop scheduled for {username} in {minutes} minutes',
            'stop_time': stop_time.isoformat(),
            'username': username,
            'job_id': job_id
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Failed to schedule job for {username}: {e}")
        logger.exception("Full exception traceback:")
        return jsonify({'error': f'Failed to schedule timer: {str(e)}'}), 500

@app.route('/cancel_timer/<username>', methods=['POST'])
def cancel_timer(username):
    """Cancel scheduled stop for the specified user"""
    job_id = get_job_id(username)
    
    try:
        scheduler.remove_job(job_id)
        logger.info(f"Cancelled timer for {username} (job_id: {job_id})")
        return jsonify({'message': f'Timer cancelled for {username}'}), 200
    except:
        logger.info(f"No timer found for {username} (job_id: {job_id})")
        return jsonify({'message': f'No timer found for {username}'}), 404

@app.route('/timer_status/<username>', methods=['GET'])
def timer_status(username):
    """Get timer status for the specified user"""
    job_id = get_job_id(username)
    
    try:
        job = scheduler.get_job(job_id)
        
        if job and job.next_run_time:
            remaining_seconds = max(0, int((job.next_run_time.replace(tzinfo=None) - datetime.now()).total_seconds()))
            
            return jsonify({
                'has_timer': True,
                'stop_time': job.next_run_time.isoformat(),
                'remaining_seconds': remaining_seconds,
                'job_id': job_id
            }), 200
        else:
            return jsonify({'has_timer': False}), 200
            
    except Exception as e:
        logger.error(f"Error checking timer status for {username}: {e}")
        return jsonify({'has_timer': False}), 200

@app.route('/timers', methods=['GET'])
def list_timers():
    """List all active timers (for debugging)"""
    jobs = []
    
    for job in scheduler.get_jobs():
        if job.id.startswith('stop_'):
            username = job.id.replace('stop_', '')
            remaining_seconds = max(0, int((job.next_run_time.replace(tzinfo=None) - datetime.now()).total_seconds()))
            
            jobs.append({
                'username': username,
                'job_id': job.id,
                'stop_time': job.next_run_time.isoformat(),
                'remaining_seconds': remaining_seconds
            })
    
    return jsonify({
        'active_timers': len(jobs),
        'timers': jobs,
        'scheduler_running': scheduler.running
    }), 200

@app.route('/stop/<username>', methods=['POST', 'GET'])
def stop(username):
    """Stop playback for the specified user"""
    
    if not JELLYFIN_API_KEY:
        return jsonify({'error': 'JELLYFIN_API_KEY not configured'}), 500
    
    # Cancel any existing timer first
    job_id = get_job_id(username)
    try:
        scheduler.remove_job(job_id)
        logger.info(f"Cancelled existing timer for {username} before immediate stop")
    except:
        pass  # No timer to cancel, that's fine
    
    # Get all sessions
    sessions = get_active_sessions()
    if sessions is None:
        return jsonify({'error': 'Failed to retrieve sessions'}), 500
    
    # Find sessions for the target user with active playback
    target_sessions = []
    for session in sessions:
        # Check if username matches and if something is playing
        user_match = session.get('UserName') == username
        is_playing = session.get('NowPlayingItem') is not None
        
        if user_match and is_playing:
            target_sessions.append(session)
    
    if not target_sessions:
        logger.info("No active playback sessions found")
        return jsonify({
            'message': 'No active playback found',
            'stopped': 0
        }), 200
    
    # Stop all matching sessions
    stopped_count = 0
    failed_sessions = []
    
    for session in target_sessions:
        session_id = session['Id']
        session_username = session.get('UserName', 'Unknown')
        playing = session.get('NowPlayingItem', {}).get('Name', 'Unknown')
        
        client = session.get('Client', 'Unknown')
        device = session.get('DeviceName', 'Unknown')
        logger.info(f"Stopping playback for {session_username}: {playing} (Client: {client}, Device: {device})")
        
        if stop_playback(session_id):
            stopped_count += 1
        else:
            failed_sessions.append(session_id)
    
    # Prepare response data
    response_data = {
        'message': f'Stopped {stopped_count} session(s)',
        'stopped': stopped_count,
        'target_user': username,
        'sessions_found': len(target_sessions),
        'actions_attempted': ['pause', 'stop', 'delete_session', 'send_message']
    }
    
    if failed_sessions:
        response_data['failed'] = failed_sessions
    
    # Return HTML for browser requests (GET) or JSON for API requests (POST)
    if request.method == 'GET':
        return render_template('stop_result.html', 
                             username=username,
                             message=response_data['message'],
                             stopped_count=stopped_count,
                             sessions_found=len(target_sessions))
    else:
        # JSON response for API calls
        if failed_sessions:
            return jsonify(response_data), 207  # Multi-status
        return jsonify(response_data), 200

@app.route('/')
@app.route('/sessions')
def list_sessions():
    """List all active sessions"""
    sessions = get_active_sessions()
    if sessions is None:
        return jsonify({'error': 'Failed to retrieve sessions'}), 500
    
    # Simplify session data for readability
    simplified = []
    for session in sessions:
        simplified.append({
            'id': session.get('Id'),
            'username': session.get('UserName'),
            'client': session.get('Client'),
            'device': session.get('DeviceName'),
            'playing': session.get('NowPlayingItem', {}).get('Name') if session.get('NowPlayingItem') else None
        })
    
    # Check if this is a browser request by looking at Accept header
    accept_header = request.headers.get('Accept', '')
    if 'text/html' in accept_header:
        # Return HTML for browser requests
        return render_template('sessions.html', sessions=simplified)
    else:
        # Return JSON for API requests
        return jsonify(simplified), 200

# Initialize scheduler when the module is imported (for gunicorn)
def init_scheduler():
    """Initialize the scheduler if it's not already running"""
    global scheduler
    if not scheduler.running:
        try:
            logger.info("🚀 Starting APScheduler...")
            logger.debug(f"📊 Scheduler config: jobstore=SQLite, executor=ThreadPool, timezone=UTC")
            
            scheduler.start()
            
            logger.info("✅ APScheduler started successfully")
            logger.info(f"📁 SQLite jobstore database: jobs.sqlite")
            
            # Get worker thread count safely
            try:
                executor = scheduler._executors['default']
                if hasattr(executor, '_max_workers'):
                    worker_count = executor._max_workers
                elif hasattr(executor, 'max_workers'):
                    worker_count = executor.max_workers
                else:
                    worker_count = "unknown"
                logger.info(f"⚙️ Worker threads: {worker_count}")
            except Exception as e:
                logger.debug(f"Could not determine worker count: {e}")
            
            # Check for existing jobs
            existing_jobs = scheduler.get_jobs()
            logger.info(f"📋 Found {len(existing_jobs)} existing jobs on startup")
            for job in existing_jobs:
                if job.next_run_time:
                    remaining = job.next_run_time.replace(tzinfo=None) - datetime.now()
                    logger.info(f"⏰ Existing job: {job.id} -> runs in {remaining}")
            
            # Register cleanup function
            atexit.register(lambda: scheduler.shutdown() if scheduler.running else None)
            
        except Exception as e:
            logger.error(f"❌ Failed to start scheduler: {e}")
            logger.exception("Scheduler startup exception:")
            raise

# For gunicorn deployment
logger.info("🔧 Initializing JAPI application...")
logger.info(f"🌐 Jellyfin URL: {JELLYFIN_URL}")
logger.info(f"🔑 API key configured: {'Yes' if JELLYFIN_API_KEY else 'No'}")

init_scheduler()

if __name__ == '__main__':
    # For direct execution (development)
    app.run(host='0.0.0.0', port=5000, debug=True)
