async function fetchAnalytics() {
  const response = await fetch(`/api/analytics/summary${window.location.search}`);
  if (!response.ok) throw new Error('Unable to load analytics');
  return response.json();
}

function labels(data) {
  return data.map(item => item.label);
}

function values(data) {
  return data.map(item => item.value);
}

function createBarChart(elementId, title, data) {
  const ctx = document.getElementById(elementId);
  if (!ctx) return;
  new Chart(ctx, {
    type: 'bar',
    data: { labels: labels(data), datasets: [{ label: title, data: values(data) }] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }
  });
}

function createLineChart(elementId, title, data) {
  const ctx = document.getElementById(elementId);
  if (!ctx) return;
  new Chart(ctx, {
    type: 'line',
    data: { labels: labels(data), datasets: [{ label: title, data: values(data), tension: 0.25 }] },
    options: { responsive: true, maintainAspectRatio: false }
  });
}

function createDoughnutChart(elementId, title, data) {
  const ctx = document.getElementById(elementId);
  if (!ctx) return;
  new Chart(ctx, {
    type: 'doughnut',
    data: { labels: labels(data), datasets: [{ label: title, data: values(data) }] },
    options: { responsive: true, maintainAspectRatio: false }
  });
}

fetchAnalytics().then(payload => {
  createBarChart('deptEventsChart', 'Events', payload.charts.events_by_department);
  createBarChart('categoryParticipationChart', 'Participations', payload.charts.participation_by_category);
  createBarChart('studentSchoolParticipationChart', 'Participations', payload.charts.participation_by_student_department);
  createDoughnutChart('dataSourceChart', 'Data source', payload.charts.data_source_mix);
  createLineChart('monthlyEventsChart', 'Events', payload.charts.monthly_events);
  createDoughnutChart('internalExternalChart', 'Participants', payload.charts.internal_external);
}).catch(error => console.error(error));
