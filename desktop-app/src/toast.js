const $ = id => document.getElementById(id);
window.guard.onToast(({ name, documents }) => {
  $('who').textContent = `Printed as ${name}`;
  $('what').textContent = documents.join(', ');
});
$('out').onclick = () => window.guard.signOut();
