document.getElementById('simulateBtn').addEventListener('click', async () => {
    const budget = document.getElementById('budgetInput').value || 5;
    const btn = document.getElementById('simulateBtn');
    const resContainer = document.getElementById('responseContainer');
    const resBox = document.getElementById('responseBox');
    
    btn.disabled = true;
    btn.textContent = 'Waking up server...';
    resContainer.classList.remove('hidden');
    resBox.innerHTML = '<p class="text-indigo-400 animate-pulse">Waking up server (may take 30s)...</p>';
    
    try {
      const response = await fetch('https://aion-protocol.onrender.com/issue', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer DEMO_KEY_123' },
        body: JSON.stringify({ budget: Number(budget), payee: '0x123' })
      });
      const data = await response.json();
      resBox.innerHTML = '<pre class="text-emerald-400 text-sm overflow-x-auto">' + JSON.stringify(data, null, 2) + '</pre>';
      btn.textContent = 'Success!';
    } catch (error) {
      resBox.innerHTML = '<p class="text-red-400">Error: Server might be sleeping. Try again.</p>';
      btn.textContent = 'Simulate $50 Spend';
    } finally {
      btn.disabled = false;
    }
  });