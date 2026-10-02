document.getElementById('loginForm').addEventListener('submit', async event => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('button');
    button.disabled = true;
    const erro = document.getElementById('erro');
    erro.textContent = '';
    try {
        const r = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ usuario: document.getElementById('usuario').value.trim(), senha: document.getElementById('senha').value }) });
        if (!r.ok) throw new Error((await r.json()).erro || 'Não foi possível entrar.');
        document.getElementById('senha').value = '';
        location.replace('/');
    } catch (e) { erro.textContent = e.message || 'Sem conexão com o painel.'; }
    finally { button.disabled = false; }
});
