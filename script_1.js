
    (function() {
        var tabs = document.querySelectorAll('#mainTabs .nav-link');
        var configPane = document.getElementById('configPane');
        var simulationPane = document.getElementById('simulationPane');
        var resultsPane = document.getElementById('resultsPane');
        
        function showTab(tabName) {
            tabs.forEach(function(tab) {
                tab.classList.remove('active');
            });
            
            configPane.style.display = 'none';
            simulationPane.style.display = 'none';
            resultsPane.style.display = 'none';
            
            if (tabName === 'config') {
                document.getElementById('config-tab').classList.add('active');
                configPane.style.display = 'block';
            } else if (tabName === 'simulation') {
                document.getElementById('simulation-tab').classList.add('active');
                simulationPane.style.display = 'block';
            } else if (tabName === 'results') {
                document.getElementById('results-tab').classList.add('active');
                resultsPane.style.display = 'block';
            }
        }
        
        tabs.forEach(function(tab) {
            tab.addEventListener('click', function() {
                var tabName = this.id.replace('-tab', '');
                showTab(tabName);
            });
        });
    })();
    