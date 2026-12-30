function export_pefd(path, time_s, vout, il, sw)
% Export synchronized Simulink traces in seconds, V, A, V.
assert(~isfile(path) && all(diff(time_s)>0));
writetable(table(time_s(:),vout(:),il(:),sw(:), ...
    'VariableNames',{'time_s','vout','il','sw'}),path);
end
