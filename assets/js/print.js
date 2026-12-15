const printCV = document.getElementById('print-cv');
if (printCV && window.print) {
  printCV.addEventListener('click', () => window.print());
  printCV.hidden = false;
}
