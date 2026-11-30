#import <Foundation/Foundation.h>
#include <Python.h>

int main(void) {
    @autoreleasepool {
        NSString *resources = [[NSBundle mainBundle] resourcePath];
        NSString *runtime = [resources stringByAppendingPathComponent:@"runtime"];
        NSString *entry = [resources stringByAppendingPathComponent:@"bootstrap.py"];
        for (NSString *library in @[@"tcl8.6", @"tk8.6"]) {
            NSString *path = [[runtime stringByAppendingPathComponent:@"lib"]
                              stringByAppendingPathComponent:library];
            setenv([library hasPrefix:@"tcl"] ? "TCL_LIBRARY" : "TK_LIBRARY",
                   path.fileSystemRepresentation, 1);
        }
        PyConfig config;
        PyConfig_InitIsolatedConfig(&config);
        config.write_bytecode = 0;
        config.site_import = 0;
        PyStatus status = PyConfig_SetBytesString(&config, &config.home, runtime.fileSystemRepresentation);
        if (!PyStatus_Exception(status))
            status = PyConfig_SetBytesString(&config, &config.run_filename, entry.fileSystemRepresentation);
        if (!PyStatus_Exception(status))
            status = Py_InitializeFromConfig(&config);
        PyConfig_Clear(&config);
        if (PyStatus_Exception(status))
            Py_ExitStatusException(status);
        return Py_RunMain();
    }
}
