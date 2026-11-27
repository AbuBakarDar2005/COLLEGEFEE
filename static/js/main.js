// Govt. Islamia Graduate College Fee System JavaScript
document.addEventListener('DOMContentLoaded', function () {
    // 1. Auto-dismiss alerts after 6 seconds
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            try {
                const bsAlert = new bootstrap.Alert(alert);
                bsAlert.close();
            } catch (e) { }
        }, 6000);
    });

    // 2. Universal Auto-Filter on Select Change for All Filter Forms
    // Automatically submits GET filter forms whenever any select dropdown or filter date changes.
    const getForms = document.querySelectorAll('form[method="get"]');
    getForms.forEach(function (form) {
        // Find all select dropdowns inside this filter form
        const selects = form.querySelectorAll('select');
        selects.forEach(function (sel) {
            sel.addEventListener('change', function () {
                // Show instant feedback on the table/card while page refreshes
                const table = document.querySelector('.table-responsive');
                if (table) {
                    table.style.opacity = '0.4';
                    table.style.pointerEvents = 'none';
                }
                form.submit();
            });
        });

        // Also auto-submit when date inputs change
        const dateInputs = form.querySelectorAll('input[type="date"]');
        dateInputs.forEach(function (dInput) {
            dInput.addEventListener('change', function () {
                const table = document.querySelector('.table-responsive');
                if (table) {
                    table.style.opacity = '0.4';
                    table.style.pointerEvents = 'none';
                }
                form.submit();
            });
        });
    });

    // 3. Dynamic installments toggle on InstallmentPlan form
    const installmentSelect = document.getElementById('installment_count_select');
    if (installmentSelect) {
        function updateInstallmentFields() {
            const val = parseInt(installmentSelect.value);
            const part3 = document.getElementById('installment_row_3');
            const part4 = document.getElementById('installment_row_4');
            if (part3) part3.style.display = (val >= 3) ? 'block' : 'none';
            if (part4) part4.style.display = (val >= 4) ? 'block' : 'none';
        }
        installmentSelect.addEventListener('change', updateInstallmentFields);
        updateInstallmentFields();
    }
});
