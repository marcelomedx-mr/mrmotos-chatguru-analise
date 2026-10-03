/* Também usado no convite: não copia nem armazena senhas. */
document.querySelectorAll('[data-password]').forEach(button => {
    button.addEventListener('click', () => {
        const input = document.getElementById(button.dataset.password);
        const mostrar = input.type === 'password';
        input.type = mostrar ? 'text' : 'password';
        button.textContent = mostrar ? 'Ocultar senha' : 'Mostrar senha';
        button.setAttribute('aria-pressed', String(mostrar));
    });
});
document.getElementById('loginForm')?.addEventListener('submit', async event => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('button[type="submit"]');
    button.disabled = true;
    button.textContent = 'Entrando…';
    const erro = document.getElementById('erro');
    erro.textContent = '';
    try {
        const r = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ usuario: document.getElementById('usuario').value.trim(), senha: document.getElementById('senha').value }) });
        if (!r.ok) throw new Error((await r.json()).erro || 'Não foi possível entrar.');
        document.getElementById('senha').value = '';
        location.replace('/');
    } catch (e) { erro.textContent = e instanceof TypeError ? 'Não foi possível conectar ao painel. Confira a conexão e tente novamente.' : e.message || 'Sem conexão com o painel.'; }
    finally { button.disabled = false; button.textContent = 'Entrar'; }
});
