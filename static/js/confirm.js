// Formularze z atrybutem data-confirm wymagają potwierdzenia przed wysłaniem
document.addEventListener('submit', event => {
  const question = event.target.dataset.confirm;
  if (question && !confirm(question)) {
    event.preventDefault();
  }
});
