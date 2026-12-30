function report = verify_stages()
% Independent ideal CCM check using fixed-step Simulink integration.
% Each interval advances three trajectories (origin and two basis states).
% Their affine combination solves the periodic boundary without a warm-up.
root = fileparts(fileparts(mfilename('fullpath')));
data = jsondecode(fileread(fullfile(root,'docs','converters.json')));
load_system('simulink');
[~,id] = fileparts(tempname);
mdl = ['pefd_' id];
new_system(mdl);
cleanup = onCleanup(@() close_system(mdl,0));
add_block('simulink/Sources/Constant',[mdl '/one'],'Value','1');
add_block('simulink/Continuous/State-Space',[mdl '/stage']);
add_block('simulink/Sinks/To Workspace',[mdl '/out'], ...
    'VariableName','states','SaveFormat','Array','MaxDataPoints','inf');
add_line(mdl,'one/1','stage/1');
add_line(mdl,'stage/1','out/1');
set_param(mdl,'SolverType','Fixed-step','Solver','ode4','FixedStep','1/512', ...
    'StopTime','1','ReturnWorkspaceOutputs','on');
report = struct([]);
for name = ["boost","forward","flyback","inverting"]
    entry = data.(name);
    for point = ["nominal","replay"]
        if point == "nominal"
            b = entry.stage;
            ref = entry.nominal;
        else
            b = entry.replay.stage;
            ref = entry.replay.result;
        end
        n = b.ratio;
        vin = b.vin;
        v = b.target;
        if name == "forward"
            d = v/(n*vin);
            assert(d*(1+b.reset_to_primary)<1);
            on = [n*vin 1];
            off = [0 1];
        elseif name == "boost"
            d = 1-vin/v;
            on = [vin 0];
            off = [vin 1];
        else
            d = v/(v+n*vin);
            on = [vin 0];
            off = [0 1/n];
        end
        assert(d>0 && d<1 && abs(d-ref.duty)<1e-12);
        x0 = [0 1 0;0 0 1];
        first = advance(mdl,b,on,d,x0);
        second = advance(mdl,b,off,1-d,reshape(first(end,:),2,3));
        final = reshape(second(end,:),2,3);
        M = final(:,2:3)-final(:,1);
        initial = (eye(2)-M)\final(:,1);
        weights = kron([1-sum(initial);initial],eye(2));
        a = first*weights;
        z = second*weights;
        wave = [a;z(2:end,:)];
        assert(all(isfinite(wave),'all') && min(wave,[],'all')>0,'Invalid CCM');
        assert(norm(wave(end,:)-wave(1,:),inf)<1e-8,'Periodic closure');
        avg = (d*trapz(a(:,2))+(1-d)*trapz(z(:,2)))/(size(a,1)-1);
        if name == "inverting", avg = -avg; end
        span = max(wave)-min(wave);
        err = abs([avg-ref.mean_v,span(2)-ref.ripple_v, ...
            max(wave(:,1))-ref.peak_a,min(wave(:,1))-ref.minimum_a, ...
            span(1)-ref.ripple_a]);
        fprintf('%s %s maxV=%.4g maxA=%.4g\n',name,point,max(err(1:2)),max(err(3:5)));
        assert(all(err<1e-6),'Disagreement in %s %s',name,point);
        report(end+1).name = name+"_"+point;
        report(end).absoluteErrors = err;
    end
end
assert(numel(report)==8);
fprintf('Simulink ideal CCM: 8/8 passed\n');
end

function states = advance(mdl,b,phase,fraction,x0)
% Normalize each interval to [0,1] to align the switching instant exactly.
k = phase(2);
dt = fraction/b.frequency;
A = dt*[0 -k/b.inductance; k/b.capacitance -b.amps/(b.target*b.capacitance)];
B = dt*[phase(1)/b.inductance;0];
set_param([mdl '/stage'],'A',mat2str(kron(eye(3),A),17), ...
    'B',mat2str(repmat(B,3,1),17),'C','eye(6)','D','zeros(6,1)', ...
    'X0',mat2str(x0(:),17));
out = sim(mdl);
states = out.states;
assert(isequal(size(states),[513 6]));
end
