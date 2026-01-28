let updateIntervals = {};

function showNotification(message, type = 'info') {
    // Remove any existing notifications
    const existingNotification = document.querySelector('.notification');
    if (existingNotification) {
        existingNotification.remove();
    }
    
    // Create new notification
    const notification = document.createElement('div');
    notification.className = `notification ${type}`;
    notification.textContent = message;
    document.body.appendChild(notification);
    
    // Auto-remove after 4 seconds
    setTimeout(() => {
        if (notification.parentNode) {
            notification.style.animation = 'slideOut 0.3s ease-out';
            setTimeout(() => {
                if (notification.parentNode) {
                    notification.remove();
                }
            }, 300);
        }
    }, 4000);
}

function stopNow(username) {
    // Show immediate feedback
    showNotification(`🛑 Stopping ${username}'s playback...`, 'info');
    
    fetch('/stop/' + username, { method: 'POST' })
        .then(response => response.json())
        .then(data => {
            console.log('Stopped:', data);
            showNotification(`✅ Playback stopped for ${username}`, 'success');
            setTimeout(() => location.reload(), 1000);
        })
        .catch(error => {
            console.error('Error:', error);
            showNotification('Failed to stop playback', 'error');
        });
}

function scheduleStop(username, minutes) {
    console.log('scheduleStop called with username:', username, 'minutes:', minutes);
    const timerDiv = document.getElementById('timer-' + username);
    
    if (!timerDiv) {
        console.error('Timer div not found for username:', username);
        showNotification('Error: Timer display not found', 'error');
        return;
    }
    
    // Clear any existing display update interval
    if (updateIntervals[username]) {
        console.log('Clearing existing interval for:', username);
        clearInterval(updateIntervals[username]);
        delete updateIntervals[username];
    }
    
    if (!minutes || minutes === '') {
        // Cancel timer on server
        fetch('/cancel_timer/' + username, { method: 'POST' })
            .then(() => {
                timerDiv.style.display = 'none';
                showNotification(`Timer cancelled for ${username}`, 'info');
            })
            .catch(error => console.error('Error:', error));
        return;
    }
    
    // Schedule timer on server
    console.log('Scheduling timer for', username, 'minutes:', minutes);
    fetch('/schedule_stop/' + username, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ minutes: parseInt(minutes) })
    })
    .then(response => {
        console.log('Response status:', response.status);
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        return response.json();
    })
    .then(data => {
        console.log('Timer scheduled successfully:', data);
        
        // Show confirmation notification
        showNotification(`⏰ Timer set! ${username}'s playback will stop in ${minutes} minute${minutes > 1 ? 's' : ''}`, 'success');
        
        // Show timer display and start updating immediately
        timerDiv.style.display = 'block';
        timerDiv.className = 'timer-display timer-active';
        
        // Start updating the display immediately
        updateTimerDisplay(username);
        
        // Set up interval to update display every second
        updateIntervals[username] = setInterval(() => {
            updateTimerDisplay(username);
        }, 1000);
    })
    .catch(error => {
        console.error('Error scheduling timer:', error);
        showNotification(`Failed to schedule timer: ${error.message}`, 'error');
    });
}

function updateTimerDisplay(username) {
    const timerDiv = document.getElementById('timer-' + username);
    if (!timerDiv) {
        console.error('Timer div not found for username:', username);
        return;
    }
    
    fetch('/timer_status/' + username)
        .then(response => {
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            return response.json();
        })
        .then(data => {
            if (data.has_timer && data.remaining_seconds > 0) {
                const mins = Math.floor(data.remaining_seconds / 60);
                const secs = data.remaining_seconds % 60;
                const displayText = `⏰ Stopping in ${mins}:${secs.toString().padStart(2, '0')}`;
                
                timerDiv.innerHTML = displayText;
                timerDiv.style.display = 'block';
                timerDiv.className = 'timer-display timer-active';
            } else {
                // Timer expired or doesn't exist - hide display and stop updates
                timerDiv.style.display = 'none';
                if (updateIntervals[username]) {
                    clearInterval(updateIntervals[username]);
                    delete updateIntervals[username];
                }
                
                // If timer just expired, refresh the page to show updated status
                if (data.remaining_seconds === 0 || !data.has_timer) {
                    setTimeout(() => location.reload(), 1000);
                }
            }
        })
        .catch(error => {
            console.error('Error updating timer display for', username, ':', error);
            // Keep timer visible but show error state
            timerDiv.innerHTML = `⏰ Timer active (connection issue)`;
        });
}

// Initialize timers on page load
document.addEventListener('DOMContentLoaded', function() {
    console.log('Page loaded, checking for existing timers...');
    
    // Find all timer divs and check if they have active timers
    const timerDivs = document.querySelectorAll('[id^="timer-"]');
    console.log('Found timer divs:', timerDivs.length);
    
    timerDivs.forEach(div => {
        const username = div.id.replace('timer-', '');
        console.log('Checking timer status for:', username);
        
        fetch('/timer_status/' + username)
            .then(response => {
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
                }
                return response.json();
            })
            .then(data => {
                console.log('Initial timer check for', username, ':', data);
                
                if (data.has_timer && data.remaining_seconds > 0) {
                    console.log('Found active timer for', username);
                    div.style.display = 'block';
                    div.className = 'timer-display timer-active';
                    
                    // Start updating immediately
                    updateTimerDisplay(username);
                    
                    // Set up interval to update display
                    updateIntervals[username] = setInterval(() => {
                        updateTimerDisplay(username);
                    }, 1000);
                } else {
                    console.log('No active timer found for', username);
                    div.style.display = 'none';
                }
            })
            .catch(error => {
                console.error('Error checking timer status for', username, ':', error);
            });
    });
});