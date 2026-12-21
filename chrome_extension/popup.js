document.getElementById('extension-id').textContent = chrome.runtime.id;
const status = document.getElementById('status');
async function update(type = 'status') {
  try {
    const state = await chrome.runtime.sendMessage({type});
    status.textContent = state.connected ? 'Connected. Start Jarvis in VS Code.' : state.error || 'Not connected. Complete the Python bridge setup, then click Connect.';
  } catch (error) { status.textContent = error.message; }
}
document.getElementById('connect').addEventListener('click', () => update('connect'));
document.getElementById('disconnect').addEventListener('click', () => update('disconnect'));
chrome.runtime.onMessage.addListener(message => {if (message.type === 'bridge_status') update();});
update();
