async function showAlert(title, message) {
    return new Promise((resolve) => {
        bootbox.alert({
            locale: 'it',
            title: title,
            message: message,
            size: 'medium',
            callback: resolve,
            centerVertical: true
        });
    });
}

async function askConfirm(title, message) {
    return new Promise((res, rej) => {
        bootbox.confirm({
            locale: 'it',
            title: title,
            centerVertical: true,
            message: message,
            callback: (result) => { res(result); },
        })
    });
}
