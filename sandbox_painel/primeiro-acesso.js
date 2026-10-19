// Página pública (não exige login): quem abre aqui ainda não tem senha — é o link de convite
// gerado por "python servidor.py --convidar-usuario". Vale por até --dias-convite dias e só uma vez.
(() => {
    const params = new URLSearchParams(location.search);
    const usuario = params.get('usuario') || '';
    const token = params.get('token') || '';
    const titulo = document.getElementById('titulo');
    const subtitulo = document.getElementById('subtitulo');
    const form = document.getElementById('form');
    const msg = document.getElementById('msg');
    const btn = document.getElementById('btn');
    const abrir = document.getElementById('abrir');

    function mostrarMsg(texto, tipo) {
        msg.textContent = texto;
        msg.className = 'msg ' + tipo;
    }

    if (!usuario || !token) {
        subtitulo.textContent = 'Link incompleto. Peça um novo convite a quem administra o painel.';
        return;
    }

    fetch(`/api/primeiro-acesso?usuario=${encodeURIComponent(usuario)}&token=${encodeURIComponent(token)}`)
        .then(r => r.json().then(d => ({ ok: r.ok, d })))
        .then(({ ok, d }) => {
            if (!ok) { subtitulo.textContent = d.erro || 'Link inválido ou vencido.'; return; }
            subtitulo.textContent = `Para o login "${d.usuario}"${d.vendedor ? ' (' + d.vendedor + ')' : ''}. O link vale só uma vez.`;
            form.classList.remove('hidden');
        })
        .catch(() => { subtitulo.textContent = 'Não foi possível falar com o servidor. Tente recarregar a página.'; });

    form.addEventListener('submit', async e => {
        e.preventDefault();
        const senha = document.getElementById('senha').value;
        const repetir = document.getElementById('repetir').value;
        msg.classList.add('hidden');
        if (senha.length < 10) return mostrarMsg('A senha precisa ter pelo menos 10 caracteres.', 'erro');
        if (senha !== repetir) return mostrarMsg('As senhas não conferem.', 'erro');
        btn.disabled = true;
        btn.textContent = 'Criando senha…';
        try {
            const r = await fetch('/api/primeiro-acesso', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ usuario, token, senha }),
            });
            const d = await r.json().catch(() => ({}));
            if (!r.ok) { mostrarMsg(d.erro || 'Não foi possível salvar a senha.', 'erro'); return; }
            form.classList.add('hidden');
            titulo.textContent = 'Senha criada! ✅';
            subtitulo.textContent = '';
            mostrarMsg('Pronto. Agora é só abrir o painel e entrar com seu usuário e a senha que você acabou de criar.', 'ok');
            abrir.classList.remove('hidden');
        } catch (err) {
            mostrarMsg('Sem conexão com o servidor.', 'erro');
        } finally {
            btn.disabled = false;
            btn.textContent = 'Criar senha e entrar';
        }
    });
})();
