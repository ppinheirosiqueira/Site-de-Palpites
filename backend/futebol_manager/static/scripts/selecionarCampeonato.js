function redirect(selectElement) {
    const selectedOption = selectElement.options[selectElement.selectedIndex];
    const url = selectedOption ? selectedOption.getAttribute('data-url') : null;
    if (url) {
        window.location.href = url;
    }
}

window.addEventListener('pageshow', () => {
    document.querySelectorAll('select.select-edicao-placeholder').forEach(select => {
        select.selectedIndex = 0;
    });
});