/* Calculations that run live on the page; tests/test_app.py checks them against Python. */
(function (g) {
  'use strict';
  // Expected money when n rooms are booked in blocks that show up or cancel together.
  function limitValue(n, cap, p, rate, walk, block) {
    var k = Math.floor(n / block), q = new Float64Array(k + 1), i, s; q[0] = 1;
    for (s = 0; s < k; s++) { for (i = k; i > 0; i--) q[i] = q[i] * (1 - p) + q[i - 1] * p; q[0] *= 1 - p; }
    var rest = n - k * block, v = 0;
    function money(x) { return rate * Math.min(x, cap) - walk * Math.max(x - cap, 0); }
    for (i = 0; i <= k; i++) v += q[i] * ((1 - p) * money(i * block) + p * money(i * block + rest));
    return v;
  }
  function bestLimit(cap, p, rate, walk, block) {
    var best = -Infinity, limit = cap, n = cap;
    while (n < 4 * cap) {
      var v = limitValue(n, cap, p, rate, walk, block);
      if (v > best + 1e-9) { best = v; limit = n; } else if (n > limit + 40 * block) break;
      n++;
    }
    return limit;
  }
  // Price and value by days to go and rooms left; demand[d] = rooms asked for at the usual price.
  function solve(rooms, demand, usual, elasticity, steps) {
    steps = steps || 20;
    var th = usual / elasticity, v = new Float64Array(rooms + 1), V = [], P = [];
    for (var d = 0; d < demand.length; d++) {
      var k = Math.max(steps, Math.ceil(demand[d] * Math.exp(elasticity) * 2));
      for (var j = 0; j < k; j++) {
        for (var n = rooms; n > 0; n--) {
          var keep = v[n] - v[n - 1], p = th + keep;
          v[n] += demand[d] / k * Math.exp(-(p - usual) / th) * (p - keep);
        }
      }
      var row = [null]; for (var m = 1; m <= rooms; m++) row.push(th + v[m] - v[m - 1]);
      V.push(Array.from(v)); P.push(row);
    }
    return { value: V, price: P };
  }
  g.LRM = { limitValue: limitValue, bestLimit: bestLimit, solve: solve };
  if (typeof module !== 'undefined') module.exports = g.LRM;
})(typeof window !== 'undefined' ? window : globalThis);
