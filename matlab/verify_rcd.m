function verify_rcd()
% Independent time integration of the default single-turn-off example.
T = 2*pi*sqrt(1e-6*120e-12);
expected = [218.817228443667 63.039398154887];
for enabled = 0:1
    diode = @(y) enabled*max(0,(y(2)-y(3)-.7)/2);
    rhs = @(t,y) [(12.4-y(2)-.1*y(1))/1e-6; ...
        (y(1)-diode(y))/120e-12; (diode(y)-enabled*y(3)/1e4)/1e-8];
    opts = odeset('RelTol',1e-9,'AbsTol',1e-11,'MaxStep',T/100);
    [~,y] = ode15s(rhs,linspace(0,6*T,60001),[2;12.4;30],opts);
    peak = 24+max(y(:,2));
    fprintf('RCD=%d peak=%.8f V end clamp=%.8f V\n',enabled,peak,y(end,3));
    assert(abs(peak-expected(enabled+1))<.001);
    if enabled
        assert(abs(y(end,3)-37.68032034)<.001);
    end
end
end
